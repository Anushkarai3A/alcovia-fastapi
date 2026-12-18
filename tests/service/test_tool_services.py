"""Service-level tests: the eight tools called directly as functions.

No HTTP layer here. Each test drives ``fn(ctx, args)`` with a real
authenticated context against the isolated dataset, which lets us probe
things the API tests cannot: repository failures propagating unchanged,
the exact order in which permission/status/datetime checks fire, the
``start == now`` boundary, and proof that a refused action leaves every
byte of state untouched.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from app.core import clock
from app.core.errors import AppError, DataError, ErrorCode
from app.core.permissions import resolve_caller
from app.repositories import dataset
from app.services.tool_dispatcher import TOOL_ARGS
from app.services.tool_impls import action_tools, read_tools


def ctx_for(caller_id: str, role: str):
    return resolve_caller(caller_id, role)


def args_for(tool_name: str, **kwargs: Any):
    return TOOL_ARGS[tool_name].model_validate(kwargs)


def _synthetic_session(
    session_id: str, start: str, status: str, student_id: str = "ST001"
) -> dict[str, Any]:
    return {
        "session_id": session_id,
        "student_id": student_id,
        "type": "mentoring",
        "mentor_name": "Test Mentor",
        "start": start,
        "duration_min": 60,
        "status": status,
        "summary_for_family": "",
        "internal_note": "must never be serialised",
    }


def _synthetic_log(log_id: str, date_str: str, student_id: str = "ST001") -> dict:
    return {
        "log_id": log_id,
        "student_id": student_id,
        "date": date_str,
        "text": "entry",
        "logged_by": "coach",
    }


# ---------------------------------------------------------------------------
# list_students
# ---------------------------------------------------------------------------


def test_list_students_parent_returns_exact_children(isolated_env: Path) -> None:
    data = read_tools.list_students(
        ctx_for("P001", "parent"), args_for("list_students")
    )
    assert [s["student_id"] for s in data["students"]] == ["ST001"]


def test_list_students_never_returns_unrelated_records(isolated_env: Path) -> None:
    data = read_tools.list_students(
        ctx_for("P002", "parent"), args_for("list_students")
    )
    ids = [s["student_id"] for s in data["students"]]
    assert ids == ["ST002"]
    assert "ST001" not in ids
    assert "ST010" not in ids


def test_list_students_name_filter_strips_and_folds_case(
    isolated_env: Path,
) -> None:
    data = read_tools.list_students(
        ctx_for("C01", "coach"), args_for("list_students", name="  ISHAAN ")
    )
    assert [s["student_id"] for s in data["students"]] == ["ST001"]


def test_list_students_filter_no_match_returns_empty(isolated_env: Path) -> None:
    data = read_tools.list_students(
        ctx_for("C01", "coach"), args_for("list_students", name="zzznoone")
    )
    assert data == {"students": []}


def test_list_students_empty_dataset_returns_empty(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(dataset, "students", list)
    data = read_tools.list_students(
        ctx_for("P001", "parent"), args_for("list_students")
    )
    assert data == {"students": []}


def test_list_students_repository_failure_propagates(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom():
        raise DataError("Cannot read students.json: disk on fire")

    monkeypatch.setattr(dataset, "students", boom)
    with pytest.raises(DataError, match="disk on fire"):
        read_tools.list_students(ctx_for("P001", "parent"), args_for("list_students"))


# ---------------------------------------------------------------------------
# get_roadmap
# ---------------------------------------------------------------------------


def test_get_roadmap_missing_roadmap_is_not_found(isolated_env: Path) -> None:
    with pytest.raises(AppError) as exc:
        read_tools.get_roadmap(
            ctx_for("P015", "parent"), args_for("get_roadmap", student_id="ST015")
        )
    assert exc.value.code is ErrorCode.NOT_FOUND


def test_get_roadmap_unreachable_student_is_forbidden(isolated_env: Path) -> None:
    with pytest.raises(AppError) as exc:
        read_tools.get_roadmap(
            ctx_for("P001", "parent"), args_for("get_roadmap", student_id="ST002")
        )
    assert exc.value.code is ErrorCode.FORBIDDEN


def test_get_roadmap_repository_failure_propagates(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(student_id: str):
        raise DataError("roadmap store offline")

    monkeypatch.setattr(dataset, "roadmap_by_student", boom)
    with pytest.raises(DataError, match="offline"):
        read_tools.get_roadmap(
            ctx_for("P001", "parent"), args_for("get_roadmap", student_id="ST001")
        )


# ---------------------------------------------------------------------------
# list_sessions — boundary conditions around the frozen clock
# ---------------------------------------------------------------------------


def test_session_starting_exactly_now_is_upcoming_but_not_past(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now_iso = clock.now().isoformat()
    monkeypatch.setattr(
        dataset,
        "sessions",
        lambda: [
            _synthetic_session("SYN1", now_iso, "scheduled"),
            _synthetic_session("SYN2", now_iso, "completed"),
        ],
    )
    upcoming = read_tools.list_sessions(
        ctx_for("ST001", "teen"),
        args_for("list_sessions", student_id="ST001", status="upcoming"),
    )
    assert [s["session_id"] for s in upcoming["sessions"]] == ["SYN1"]

    past = read_tools.list_sessions(
        ctx_for("ST001", "teen"),
        args_for("list_sessions", student_id="ST001", status="past"),
    )
    assert past["sessions"] == []  # an equal instant has not started yet

    everything = read_tools.list_sessions(
        ctx_for("ST001", "teen"), args_for("list_sessions", student_id="ST001")
    )
    assert len(everything["sessions"]) == 2


def test_list_sessions_output_never_includes_internal_note(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        dataset,
        "sessions",
        lambda: [_synthetic_session("SYN1", "2027-01-01T10:00:00+05:30", "scheduled")],
    )
    data = read_tools.list_sessions(
        ctx_for("ST001", "teen"), args_for("list_sessions", student_id="ST001")
    )
    assert "internal_note" not in json.dumps(data)
    assert "must never be serialised" not in json.dumps(data)


def test_list_sessions_repository_failure_propagates(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom():
        raise DataError("session store offline")

    monkeypatch.setattr(dataset, "sessions", boom)
    with pytest.raises(DataError, match="offline"):
        read_tools.list_sessions(
            ctx_for("ST001", "teen"), args_for("list_sessions", student_id="ST001")
        )


# ---------------------------------------------------------------------------
# get_progress — range boundaries
# ---------------------------------------------------------------------------


def test_progress_equal_range_returns_exactly_that_day(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        dataset,
        "progress_logs",
        lambda: [
            _synthetic_log("L1", "2026-12-10"),
            _synthetic_log("L2", "2026-12-15"),
            _synthetic_log("L3", "2026-12-20"),
        ],
    )
    data = read_tools.get_progress(
        ctx_for("P001", "parent"),
        args_for(
            "get_progress",
            student_id="ST001",
            **{"from": "2026-12-15", "to": "2026-12-15"},
        ),
    )
    assert [e["log_id"] for e in data["entries"]] == ["L2"]
    assert data["entries"][0]["date"] == "2026-12-15"


def test_progress_from_date_is_inclusive_day_before_excluded(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        dataset,
        "progress_logs",
        lambda: [
            _synthetic_log("L1", "2026-12-14"),
            _synthetic_log("L2", "2026-12-15"),
        ],
    )
    data = read_tools.get_progress(
        ctx_for("P001", "parent"),
        args_for("get_progress", student_id="ST001", **{"from": "2026-12-15"}),
    )
    assert [e["log_id"] for e in data["entries"]] == ["L2"]


def test_progress_reversed_range_is_invalid_request(isolated_env: Path) -> None:
    with pytest.raises(AppError) as exc:
        read_tools.get_progress(
            ctx_for("P001", "parent"),
            args_for(
                "get_progress",
                student_id="ST001",
                **{"from": "2026-12-20", "to": "2026-12-10"},
            ),
        )
    assert exc.value.code is ErrorCode.INVALID_REQUEST


def test_progress_repository_failure_propagates(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom():
        raise DataError("progress store offline")

    monkeypatch.setattr(dataset, "progress_logs", boom)
    with pytest.raises(DataError, match="offline"):
        read_tools.get_progress(
            ctx_for("P001", "parent"), args_for("get_progress", student_id="ST001")
        )


# ---------------------------------------------------------------------------
# search_faqs — determinism and audience filtering
# ---------------------------------------------------------------------------


def test_search_faqs_stopword_only_query_returns_empty_not_error(
    isolated_env: Path,
) -> None:
    data = read_tools.search_faqs(
        ctx_for("ST001", "teen"), args_for("search_faqs", query="the of and to")
    )
    assert data == {"results": []}


def test_search_faqs_is_deterministic(isolated_env: Path) -> None:
    args = args_for("search_faqs", query="reschedule session")
    first = read_tools.search_faqs(ctx_for("ST001", "teen"), args)
    second = read_tools.search_faqs(ctx_for("ST001", "teen"), args)
    assert first["results"], "expected at least one match"
    assert first == second


def test_search_faqs_internal_hidden_from_non_coaches_direct(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    faqs = [
        {
            "faq_id": "F900",
            "question": "What is the escalation SLA?",
            "answer": "Two hours for wellbeing cases.",
            "updated_at": "2026-01-01",
            "audience": "internal",
        },
        {
            "faq_id": "F901",
            "question": "How do I ask for help?",
            "answer": "Mention escalation to your coach.",
            "updated_at": "2026-01-01",
            "audience": "all",
        },
    ]
    monkeypatch.setattr(dataset, "faqs", lambda: faqs)
    coach = read_tools.search_faqs(
        ctx_for("C01", "coach"), args_for("search_faqs", query="escalation")
    )
    teen = read_tools.search_faqs(
        ctx_for("ST001", "teen"), args_for("search_faqs", query="escalation")
    )
    coach_ids = [f["faq_id"] for f in coach["results"]]
    teen_ids = [f["faq_id"] for f in teen["results"]]
    assert "F900" in coach_ids
    assert "F900" not in teen_ids
    assert "F901" in teen_ids


# ---------------------------------------------------------------------------
# reschedule_session — check order, boundaries, no partial mutation
# ---------------------------------------------------------------------------


def test_reschedule_forbidden_call_does_not_touch_any_state(
    isolated_env: Path,
) -> None:
    before = copy.deepcopy(dataset.sessions())
    with pytest.raises(AppError) as exc:
        action_tools.reschedule_session(
            ctx_for("P001", "parent"),
            args_for(
                "reschedule_session",
                session_id="S005",
                new_datetime="2027-03-01T17:00:00+05:30",
            ),
        )
    assert exc.value.code is ErrorCode.FORBIDDEN
    assert dataset.sessions() == before
    assert dataset.action_entries() == []


def test_reschedule_checks_permission_before_session_status(
    isolated_env: Path,
) -> None:
    # S013 is completed and belongs to ST001; P002 must be refused as
    # forbidden, not told "completed" (which would leak its status).
    with pytest.raises(AppError) as exc:
        action_tools.reschedule_session(
            ctx_for("P002", "parent"),
            args_for(
                "reschedule_session",
                session_id="S013",
                new_datetime="2027-03-01T17:00:00+05:30",
            ),
        )
    assert exc.value.code is ErrorCode.FORBIDDEN
    assert "completed" not in exc.value.message


def test_reschedule_checks_status_before_datetime_parsing(
    isolated_env: Path,
) -> None:
    with pytest.raises(AppError) as exc:
        action_tools.reschedule_session(
            ctx_for("P001", "parent"),
            args_for(
                "reschedule_session",
                session_id="S013",
                new_datetime="not-a-datetime",
            ),
        )
    assert exc.value.code is ErrorCode.INVALID_REQUEST
    assert "completed" in exc.value.message
    assert dataset.action_entries() == []


def test_reschedule_exactly_now_is_rejected_as_not_future(
    isolated_env: Path,
) -> None:
    now_iso = clock.now().isoformat()
    with pytest.raises(AppError) as exc:
        action_tools.reschedule_session(
            ctx_for("P001", "parent"),
            args_for("reschedule_session", session_id="S001", new_datetime=now_iso),
        )
    assert exc.value.code is ErrorCode.INVALID_REQUEST
    assert "future" in exc.value.message
    assert dataset.action_entries() == []


def test_reschedule_unknown_session_is_not_found(isolated_env: Path) -> None:
    with pytest.raises(AppError) as exc:
        action_tools.reschedule_session(
            ctx_for("P001", "parent"),
            args_for(
                "reschedule_session",
                session_id="S999",
                new_datetime="2027-03-01T17:00:00+05:30",
            ),
        )
    assert exc.value.code is ErrorCode.NOT_FOUND


def test_reschedule_success_updates_sessions_and_action_log(
    isolated_env: Path,
) -> None:
    data = action_tools.reschedule_session(
        ctx_for("P014", "parent"),
        args_for(
            "reschedule_session",
            session_id="S005",
            new_datetime="2026-12-28T17:30:00+05:30",
        ),
    )
    assert data["session"]["start"] == "2026-12-28T17:30:00+05:30"
    stored = next(s for s in dataset.sessions() if s["session_id"] == "S005")
    assert stored["start"] == "2026-12-28T17:30:00+05:30"
    entries = dataset.action_entries()
    assert len(entries) == 1
    assert entries[0]["at"] == clock.now().isoformat()


# ---------------------------------------------------------------------------
# escalate_to_coach / log_feedback
# ---------------------------------------------------------------------------


def test_escalate_uses_students_assigned_coach(isolated_env: Path) -> None:
    data = action_tools.escalate_to_coach(
        ctx_for("P001", "parent"),
        args_for(
            "escalate_to_coach",
            student_id="ST001",
            reason="mentor_change",
            summary="Needs attention.",
        ),
    )
    assert set(data["task"]) == {"task_id", "student_id", "coach_id", "reason"}
    assert data["task"]["coach_id"] == "C01"
    assert data["task"]["task_id"] == "T-0001"


def test_escalate_with_dangling_coach_reference_does_not_crash(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = dataset.student_by_id

    def patched(student_id: str):
        record = original(student_id)
        if record is not None and record["student_id"] == "ST001":
            record = dict(record, coach_id=None)
        return record

    monkeypatch.setattr(dataset, "student_by_id", patched)
    data = action_tools.escalate_to_coach(
        ctx_for("P001", "parent"),
        args_for(
            "escalate_to_coach",
            student_id="ST001",
            reason="other",
            summary="x",
        ),
    )
    assert data["task"]["coach_id"] is None
    assert dataset.action_count("escalate_to_coach") == 1


def test_log_feedback_success_keeps_text_out_of_response(
    isolated_env: Path,
) -> None:
    data = action_tools.log_feedback(
        ctx_for("ST001", "teen"),
        args_for("log_feedback", student_id="ST001", text="Workshop was too fast"),
    )
    assert data == {"feedback": {"feedback_id": "FB-0001", "student_id": "ST001"}}
    entries = dataset.action_entries()
    assert entries[0]["args"]["text"] == "Workshop was too fast"
    assert "Workshop was too fast" not in json.dumps(data)

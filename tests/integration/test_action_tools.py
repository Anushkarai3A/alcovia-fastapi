"""Integration tests for the three action tools.

Covers the sample-call contracts, permission refusals, invalid states,
persistence across calls, and the action log (successful calls only).
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.repositories import dataset
from tests.api_helpers import call, error_of


def session_start(client: TestClient, student_id: str, session_id: str) -> str | None:
    body = call(
        client, "list_sessions", student_id, "teen", {"student_id": student_id}
    ).json()
    for session in body["data"]["sessions"]:
        if session["session_id"] == session_id:
            return session["start"]
    return None


# ---------------------------------------------------------------------------
# reschedule_session
# ---------------------------------------------------------------------------


def test_reschedule_matches_sample(client: TestClient, sample_for) -> None:
    sample = sample_for("reschedule_session")
    response = client.post("/tools/reschedule_session", json=sample["request"])
    assert response.status_code == 200
    assert response.json() == sample["response"]


def test_reschedule_is_visible_to_later_calls(client: TestClient, sample_for) -> None:
    sample = sample_for("reschedule_session")
    client.post("/tools/reschedule_session", json=sample["request"])
    start = session_start(client, "ST014", "S005")
    assert start == "2026-12-28T17:30:00+05:30"


def test_reschedule_persists_to_working_copy_not_pristine(
    client: TestClient, sample_for, data_copy: Path
) -> None:
    pristine_before = (data_copy / "sessions.json").read_bytes()
    sample = sample_for("reschedule_session")
    client.post("/tools/reschedule_session", json=sample["request"])
    assert (data_copy / "sessions.json").read_bytes() == pristine_before
    working = data_copy / "runtime" / "sessions.json"
    assert working.exists()
    records = json.loads(working.read_text(encoding="utf-8"))
    s005 = next(r for r in records if r["session_id"] == "S005")
    assert s005["start"] == "2026-12-28T17:30:00+05:30"


def test_reschedule_completed_session_refused(client: TestClient) -> None:
    response = call(
        client,
        "reschedule_session",
        "P001",
        "parent",
        {"session_id": "S013", "new_datetime": "2027-03-01T17:00:00+05:30"},
    )
    error = error_of(response)
    assert error["code"] == "invalid_request"
    assert "completed" in error["message"]
    assert dataset.action_count("reschedule_session") == 0


def test_reschedule_cancelled_session_refused(client: TestClient) -> None:
    response = call(
        client,
        "reschedule_session",
        "P005",
        "parent",
        {"session_id": "S009", "new_datetime": "2027-03-01T17:00:00+05:30"},
    )
    error = error_of(response)
    assert error["code"] == "invalid_request"
    assert "cancelled" in error["message"]
    assert dataset.action_count("reschedule_session") == 0


def test_reschedule_unknown_session_not_found(client: TestClient) -> None:
    response = call(
        client,
        "reschedule_session",
        "P001",
        "parent",
        {"session_id": "S999", "new_datetime": "2027-03-01T17:00:00+05:30"},
    )
    assert error_of(response)["code"] == "not_found"
    assert dataset.action_count("reschedule_session") == 0


def test_reschedule_other_family_session_forbidden(client: TestClient) -> None:
    response = call(
        client,
        "reschedule_session",
        "P001",
        "parent",
        {"session_id": "S003", "new_datetime": "2027-03-01T17:00:00+05:30"},
    )
    assert error_of(response)["code"] == "forbidden"
    assert dataset.action_count("reschedule_session") == 0


def test_reschedule_unassigned_coach_forbidden(client: TestClient) -> None:
    # S003 belongs to ST006, coached by C02; C01 tries to move it.
    response = call(
        client,
        "reschedule_session",
        "C01",
        "coach",
        {"session_id": "S003", "new_datetime": "2027-03-01T17:00:00+05:30"},
    )
    assert error_of(response)["code"] == "forbidden"
    assert dataset.action_count("reschedule_session") == 0


def test_reschedule_teen_own_session_allowed(client: TestClient) -> None:
    response = call(
        client,
        "reschedule_session",
        "ST001",
        "teen",
        {"session_id": "S001", "new_datetime": "2027-03-01T17:00:00+05:30"},
    )
    body = response.json()
    assert body["ok"] is True
    assert body["data"]["session"]["start"] == "2027-03-01T17:00:00+05:30"


def test_reschedule_to_past_refused(client: TestClient) -> None:
    response = call(
        client,
        "reschedule_session",
        "P001",
        "parent",
        {"session_id": "S001", "new_datetime": "2020-01-01T17:00:00+05:30"},
    )
    error = error_of(response)
    assert error["code"] == "invalid_request"
    assert "future" in error["message"]
    assert dataset.action_count("reschedule_session") == 0


def test_reschedule_without_timezone_needs_clarification(client: TestClient) -> None:
    response = call(
        client,
        "reschedule_session",
        "P001",
        "parent",
        {"session_id": "S001", "new_datetime": "2027-03-01T17:00:00"},
    )
    error = error_of(response)
    assert error["code"] == "needs_clarification"
    assert "timezone" in error["message"]
    assert dataset.action_count("reschedule_session") == 0


def test_reschedule_malformed_datetime_invalid(client: TestClient) -> None:
    response = call(
        client,
        "reschedule_session",
        "P001",
        "parent",
        {"session_id": "S001", "new_datetime": "next Tuesday"},
    )
    assert error_of(response)["code"] == "invalid_request"
    assert dataset.action_count("reschedule_session") == 0


def test_reschedule_missing_arg_invalid(client: TestClient) -> None:
    response = call(
        client, "reschedule_session", "P001", "parent", {"session_id": "S001"}
    )
    error = error_of(response)
    assert error["code"] == "invalid_request"
    assert "new_datetime" in error["message"]


# ---------------------------------------------------------------------------
# escalate_to_coach
# ---------------------------------------------------------------------------


def test_escalate_matches_sample(client: TestClient, sample_for) -> None:
    sample = sample_for("escalate_to_coach")
    response = client.post("/tools/escalate_to_coach", json=sample["request"])
    assert response.status_code == 200
    assert response.json() == sample["response"]


def test_escalate_target_coach_comes_from_student_record(client: TestClient) -> None:
    body = call(
        client,
        "escalate_to_coach",
        "P001",
        "parent",
        {"student_id": "ST001", "reason": "other", "summary": "Something came up."},
    ).json()
    assert body["data"]["task"]["coach_id"] == "C01"


def test_escalate_task_ids_increment(client: TestClient) -> None:
    args = {"student_id": "ST001", "reason": "other", "summary": "Note."}
    first = call(client, "escalate_to_coach", "P001", "parent", args).json()
    second = call(client, "escalate_to_coach", "P001", "parent", args).json()
    assert first["data"]["task"]["task_id"] == "T-0001"
    assert second["data"]["task"]["task_id"] == "T-0002"


def test_escalate_never_echoes_summary(client: TestClient) -> None:
    body = call(
        client,
        "escalate_to_coach",
        "P001",
        "parent",
        {"student_id": "ST001", "reason": "other", "summary": "Private note."},
    ).json()
    task = body["data"]["task"]
    assert set(task) == {"task_id", "student_id", "coach_id", "reason"}
    assert "Private note" not in json.dumps(body)


def test_escalate_other_family_forbidden(client: TestClient) -> None:
    response = call(
        client,
        "escalate_to_coach",
        "P001",
        "parent",
        {"student_id": "ST002", "reason": "other", "summary": "Nope."},
    )
    assert error_of(response)["code"] == "forbidden"
    assert dataset.action_count("escalate_to_coach") == 0


def test_escalate_teen_other_student_forbidden(client: TestClient) -> None:
    response = call(
        client,
        "escalate_to_coach",
        "ST001",
        "teen",
        {"student_id": "ST002", "reason": "other", "summary": "Nope."},
    )
    assert error_of(response)["code"] == "forbidden"
    assert dataset.action_count("escalate_to_coach") == 0


def test_escalate_unknown_student_not_found(client: TestClient) -> None:
    response = call(
        client,
        "escalate_to_coach",
        "P001",
        "parent",
        {"student_id": "ST999", "reason": "other", "summary": "Nope."},
    )
    assert error_of(response)["code"] == "not_found"


def test_escalate_missing_summary_invalid(client: TestClient) -> None:
    response = call(
        client,
        "escalate_to_coach",
        "P001",
        "parent",
        {"student_id": "ST001", "reason": "other"},
    )
    error = error_of(response)
    assert error["code"] == "invalid_request"
    assert "summary" in error["message"]


# ---------------------------------------------------------------------------
# log_feedback
# ---------------------------------------------------------------------------


def test_log_feedback_matches_sample(client: TestClient, sample_for) -> None:
    sample = sample_for("log_feedback")
    response = client.post("/tools/log_feedback", json=sample["request"])
    assert response.status_code == 200
    assert response.json() == sample["response"]


def test_log_feedback_never_echoes_text(client: TestClient) -> None:
    body = call(
        client,
        "log_feedback",
        "ST001",
        "teen",
        {"student_id": "ST001", "text": "The workshop was too fast."},
    ).json()
    feedback = body["data"]["feedback"]
    assert set(feedback) == {"feedback_id", "student_id"}
    assert "too fast" not in json.dumps(body)


def test_log_feedback_ids_increment(client: TestClient) -> None:
    args = {"student_id": "ST001", "text": "Note one."}
    first = call(client, "log_feedback", "ST001", "teen", args).json()
    second = call(client, "log_feedback", "ST001", "teen", args).json()
    assert first["data"]["feedback"]["feedback_id"] == "FB-0001"
    assert second["data"]["feedback"]["feedback_id"] == "FB-0002"


def test_log_feedback_parent_other_family_forbidden(client: TestClient) -> None:
    response = call(
        client,
        "log_feedback",
        "P001",
        "parent",
        {"student_id": "ST010", "text": "Complaint."},
    )
    assert error_of(response)["code"] == "forbidden"
    assert dataset.action_count("log_feedback") == 0


def test_log_feedback_blank_text_invalid(client: TestClient) -> None:
    response = call(
        client, "log_feedback", "ST001", "teen", {"student_id": "ST001", "text": " "}
    )
    assert error_of(response)["code"] == "invalid_request"


# ---------------------------------------------------------------------------
# Action log contents
# ---------------------------------------------------------------------------


def test_action_log_records_successful_calls(client: TestClient) -> None:
    call(
        client,
        "log_feedback",
        "ST001",
        "teen",
        {"student_id": "ST001", "text": "Note."},
    )
    call(
        client,
        "escalate_to_coach",
        "P001",
        "parent",
        {"student_id": "ST001", "reason": "other", "summary": "Sum."},
    )
    entries = dataset.action_entries()
    assert [entry["tool"] for entry in entries] == [
        "log_feedback",
        "escalate_to_coach",
    ]
    assert entries[0]["caller_id"] == "ST001"
    assert entries[0]["role"] == "teen"
    assert entries[0]["at"] == "2026-12-21T10:00:00+05:30"  # meta clock


def test_action_log_excludes_refused_calls(client: TestClient) -> None:
    call(
        client,
        "reschedule_session",
        "P001",
        "parent",
        {"session_id": "S013", "new_datetime": "2027-03-01T17:00:00+05:30"},
    )
    call(
        client,
        "log_feedback",
        "P001",
        "parent",
        {"student_id": "ST002", "text": "Nope."},
    )
    assert dataset.action_entries() == []

"""Unit tests for the domain dataset repository.

These tests verify record counts, the duplicate-session collapse, the
case-insensitive id lookups, the pristine/runtime split and reset
behaviour. None of them may modify the original files in ``data/``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.core.errors import DataError
from app.repositories import dataset

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PRISTINE_DATA_DIR = PROJECT_ROOT / "data"


def _pristine_bytes(name: str) -> bytes:
    return (PRISTINE_DATA_DIR / name).read_bytes()


def test_record_counts(isolated_env: Path) -> None:
    assert len(dataset.students()) == 15
    assert len(dataset.parents()) == 15
    assert len(dataset.coaches()) == 3
    assert len(dataset.roadmaps()) == 14
    assert len(dataset.progress_logs()) == 57
    assert len(dataset.faqs()) == 24
    assert len(dataset.sessions()) == 68  # 69 records, S057 duplicated


def test_sessions_are_deduplicated_by_session_id(isolated_env: Path) -> None:
    ids = [session["session_id"] for session in dataset.sessions()]
    assert ids.count("S057") == 1


def test_student_lookup_is_case_insensitive(isolated_env: Path) -> None:
    assert dataset.student_by_id("st001")["name"] == "Ishaan Verma"
    assert dataset.student_by_id("ST001")["name"] == "Ishaan Verma"
    assert dataset.student_by_id("ST999") is None


def test_parent_and_coach_lookups(isolated_env: Path) -> None:
    assert dataset.parent_by_id("P014")["name"] == "Joseph D'Souza"
    assert dataset.coach_by_id("c02")["name"] == "Dev Arora"
    assert dataset.parent_by_id("P999") is None


def test_session_and_roadmap_lookups(isolated_env: Path) -> None:
    assert dataset.session_by_id("S001")["student_id"] == "ST001"
    assert dataset.session_by_id("S999") is None
    assert dataset.roadmap_by_student("ST001")["updated_at"] == "2026-12-01"
    assert dataset.roadmap_by_student("ST015") is None  # no roadmap in data


def test_meta_returns_object(isolated_env: Path) -> None:
    assert dataset.meta()["now"] == "2026-12-21T10:00:00+05:30"


def test_initial_sessions_come_from_working_copy_when_present(
    isolated_env: Path, data_copy: Path
) -> None:
    working = data_copy / "runtime" / "sessions.json"
    assert not working.exists()
    original = dataset.sessions()

    records = dataset.sessions()
    records[0]["start"] = "2027-06-01T10:00:00+05:30"
    dataset.save_sessions(records)

    assert working.exists()
    assert dataset.sessions()[0]["start"] == "2027-06-01T10:00:00+05:30"
    assert dataset.sessions()[1:] == original[1:]


def test_saving_sessions_never_touches_the_pristine_file(
    isolated_env: Path, data_copy: Path
) -> None:
    before = _pristine_bytes("sessions.json")
    records = dataset.sessions()
    records[0]["status"] = "cancelled"
    dataset.save_sessions(records)
    assert _pristine_bytes("sessions.json") == before
    assert (data_copy / "sessions.json").read_bytes() == before


def test_working_copy_survives_between_reads(isolated_env: Path) -> None:
    records = dataset.sessions()
    target = next(s for s in records if s["session_id"] == "S001")
    target["start"] = "2027-02-01T09:00:00+05:30"
    dataset.save_sessions(records)
    reopened = next(s for s in dataset.sessions() if s["session_id"] == "S001")
    assert reopened["start"] == "2027-02-01T09:00:00+05:30"


def test_malformed_working_copy_raises_data_error(isolated_env: Path) -> None:
    working = Path(isolated_env) / "data" / "runtime" / "sessions.json"
    working.parent.mkdir(parents=True, exist_ok=True)
    working.write_text("{ broken", encoding="utf-8")
    with pytest.raises(DataError, match="Malformed JSON"):
        dataset.sessions()


def test_action_log_append_count_and_reset(isolated_env: Path) -> None:
    assert dataset.action_entries() == []
    dataset.append_action({"tool": "escalate_to_coach", "caller_id": "P009"})
    dataset.append_action({"tool": "log_feedback", "caller_id": "ST010"})
    dataset.append_action({"tool": "escalate_to_coach", "caller_id": "P001"})
    assert len(dataset.action_entries()) == 3
    assert dataset.action_count("escalate_to_coach") == 2
    assert dataset.action_count("log_feedback") == 1
    assert dataset.action_count("reschedule_session") == 0


def test_reset_restores_sessions_and_clears_action_log(
    isolated_env: Path, data_copy: Path
) -> None:
    pristine = dataset.sessions()
    records = dataset.sessions()
    records[0]["start"] = "2027-06-01T10:00:00+05:30"
    dataset.save_sessions(records)
    dataset.append_action({"tool": "log_feedback", "caller_id": "ST010"})
    assert dataset.sessions() != pristine

    dataset.reset()

    assert dataset.sessions() == pristine
    assert dataset.action_entries() == []
    assert not (data_copy / "runtime" / "sessions.json").exists()
    assert not (data_copy / "runtime").exists()


def test_reset_is_idempotent(isolated_env: Path) -> None:
    dataset.reset()
    dataset.reset()
    assert dataset.action_entries() == []
    assert len(dataset.sessions()) == 68


def test_missing_dataset_file_raises_data_error(
    isolated_env: Path, data_copy: Path
) -> None:
    (data_copy / "faqs.json").unlink()
    with pytest.raises(DataError, match="not found"):
        dataset.faqs()


def test_non_array_dataset_file_raises_data_error(
    isolated_env: Path, data_copy: Path
) -> None:
    (data_copy / "faqs.json").write_text(json.dumps({"oops": True}), encoding="utf-8")
    with pytest.raises(DataError, match="JSON array"):
        dataset.faqs()


def test_dataset_file_with_scalar_records_raises_data_error(
    isolated_env: Path, data_copy: Path
) -> None:
    (data_copy / "faqs.json").write_text("[1, 2, 3]", encoding="utf-8")
    with pytest.raises(DataError, match="only JSON objects"):
        dataset.faqs()


def test_runtime_sessions_copy_must_be_an_array(
    isolated_env: Path, data_copy: Path
) -> None:
    runtime = data_copy / "runtime"
    runtime.mkdir(exist_ok=True)
    (runtime / "sessions.json").write_text('{"x": 1}', encoding="utf-8")
    with pytest.raises(DataError, match="JSON array"):
        dataset.sessions()


def test_meta_file_must_be_an_object(isolated_env: Path, data_copy: Path) -> None:
    (data_copy / "meta.json").write_text('["not", "an", "object"]', encoding="utf-8")
    with pytest.raises(DataError, match="JSON object"):
        dataset.meta()


def test_reset_reports_failure_when_working_copy_cannot_be_removed(
    isolated_env: Path, data_copy: Path
) -> None:
    dataset.append_action({"tool": "log_feedback", "caller_id": "ST010"})
    working = data_copy / "runtime" / "sessions.json"
    working.mkdir(parents=True)
    (working / "child.txt").write_text("blocks unlink", encoding="utf-8")

    with pytest.raises(DataError, match="Cannot remove"):
        dataset.reset()

    # The failure happens before the log is cleared: no partial reset.
    assert len(dataset.action_entries()) == 1


def test_pristine_files_untouched_after_full_test_cycle(isolated_env: Path) -> None:
    before = {p.name: p.read_bytes() for p in PRISTINE_DATA_DIR.glob("*.json")}
    records = dataset.sessions()
    dataset.save_sessions(records)
    dataset.append_action({"tool": "log_feedback", "caller_id": "ST010"})
    dataset.reset()
    after = {p.name: p.read_bytes() for p in PRISTINE_DATA_DIR.glob("*.json")}
    assert before == after

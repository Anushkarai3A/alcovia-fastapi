"""Security tests for response serialisation (field allowlists).

A privacy regression here would leak internal notes, contact details or
staff-only fields, so each output shape is pinned to its exact key set.
"""

from __future__ import annotations

from pathlib import Path

from app.repositories import dataset
from app.services import serializers


def test_student_summary_excludes_private_fields(isolated_env: Path) -> None:
    record = dataset.student_by_id("ST001")
    output = serializers.student_summary(record)
    assert set(output) == {"student_id", "name", "grade", "coach_id", "status"}
    assert "phone" not in output
    assert "parent_ids" not in output
    assert "joined_on" not in output
    assert "email" not in output


def test_session_output_excludes_internal_note_and_mentor_id(
    isolated_env: Path,
) -> None:
    record = dataset.session_by_id("S001")
    output = serializers.session_output(record)
    assert set(output) == {
        "session_id",
        "student_id",
        "type",
        "mentor_name",
        "start",
        "duration_min",
        "status",
        "summary",
    }
    assert "internal_note" not in output
    assert "mentor_id" not in output
    assert "summary_for_family" not in output


def test_session_summary_maps_empty_string_to_null(isolated_env: Path) -> None:
    scheduled = serializers.session_output(dataset.session_by_id("S001"))
    assert scheduled["summary"] is None
    completed = serializers.session_output(dataset.session_by_id("S013"))
    assert isinstance(completed["summary"], str) and completed["summary"]


def test_session_with_internal_note_never_exposes_it(isolated_env: Path) -> None:
    # S009 is cancelled with a populated internal_note in the source data.
    record = dataset.session_by_id("S009")
    assert record["internal_note"], "expected test data with an internal note"
    output = serializers.session_output(record)
    assert "internal_note" not in output
    assert "Family travelling" not in str(output)


def test_progress_entry_excludes_logged_by(isolated_env: Path) -> None:
    record = dataset.progress_logs()[0]
    output = serializers.progress_entry(record)
    assert set(output) == {"log_id", "student_id", "date", "text"}
    assert "logged_by" not in output


def test_faq_output_excludes_category_and_audience(isolated_env: Path) -> None:
    record = dataset.faqs()[0]
    output = serializers.faq_output(record)
    assert set(output) == {"faq_id", "question", "answer", "updated_at"}
    assert "audience" not in output


def test_roadmap_output_is_deep_allowlisted(isolated_env: Path) -> None:
    record = dataset.roadmap_by_student("ST001")
    output = serializers.roadmap_output(record)
    assert set(output) == {"student_id", "updated_at", "goals"}
    for goal in output["goals"]:
        assert set(goal) == {"goal_id", "title", "milestones"}
        for milestone in goal["milestones"]:
            assert set(milestone) == {
                "milestone_id",
                "title",
                "status",
                "due_date",
            }


def test_serialised_records_are_copies_not_references(isolated_env: Path) -> None:
    record = dataset.session_by_id("S001")
    output = serializers.session_output(record)
    output["start"] = "MUTATED"
    assert record["start"] != "MUTATED"

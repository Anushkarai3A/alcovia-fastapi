"""Unit tests for the eight Pydantic argument models.

These verify the validation contract directly (no HTTP): blank strings
are rejected everywhere, optionals default to null, extras are ignored,
and the ``from`` alias round-trips. Only constraints the assignment
establishes are enforced.
"""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.tool_args import (
    EscalateToCoachArgs,
    GetProgressArgs,
    GetRoadmapArgs,
    ListSessionsArgs,
    ListStudentsArgs,
    LogFeedbackArgs,
    RescheduleSessionArgs,
    SearchFaqsArgs,
)

VALID_PAYLOADS: dict[str, tuple[type, dict[str, Any]]] = {
    "list_students": (ListStudentsArgs, {}),
    "get_roadmap": (GetRoadmapArgs, {"student_id": "ST001"}),
    "list_sessions": (ListSessionsArgs, {"student_id": "ST001"}),
    "get_progress": (GetProgressArgs, {"student_id": "ST001"}),
    "search_faqs": (SearchFaqsArgs, {"query": "how do I reschedule"}),
    "reschedule_session": (
        RescheduleSessionArgs,
        {"session_id": "S001", "new_datetime": "2027-03-01T17:00:00+05:30"},
    ),
    "escalate_to_coach": (
        EscalateToCoachArgs,
        {"student_id": "ST001", "reason": "other", "summary": "Needs attention."},
    ),
    "log_feedback": (
        LogFeedbackArgs,
        {"student_id": "ST001", "text": "The session went well."},
    ),
}

# Required string field per model, used for blank/wrong-type probes.
# (list_students is omitted: every one of its fields is optional.)
REQUIRED_STRING_FIELDS: dict[str, tuple[type, str]] = {
    "get_roadmap": (GetRoadmapArgs, "student_id"),
    "list_sessions": (ListSessionsArgs, "student_id"),
    "get_progress": (GetProgressArgs, "student_id"),
    "search_faqs": (SearchFaqsArgs, "query"),
    "reschedule_session": (RescheduleSessionArgs, "session_id"),
    "escalate_to_coach": (EscalateToCoachArgs, "student_id"),
    "log_feedback": (LogFeedbackArgs, "student_id"),
}


@pytest.mark.parametrize("name", sorted(VALID_PAYLOADS))
def test_valid_payloads_validate(name: str) -> None:
    model, payload = VALID_PAYLOADS[name]
    instance = model.model_validate(payload)
    assert isinstance(instance, model)


@pytest.mark.parametrize("name", sorted(REQUIRED_STRING_FIELDS))
def test_blank_required_strings_are_rejected(name: str) -> None:
    model, field = REQUIRED_STRING_FIELDS[name]
    for blank in ("", "   ", "\t", "\n "):
        with pytest.raises(ValidationError):
            model.model_validate({**VALID_PAYLOADS[name][1], field: blank})


@pytest.mark.parametrize("name", sorted(REQUIRED_STRING_FIELDS))
def test_non_string_required_fields_are_rejected(name: str) -> None:
    model, field = REQUIRED_STRING_FIELDS[name]
    for wrong in (7, None, ["ST001"], {"id": "ST001"}):
        with pytest.raises(ValidationError):
            model.model_validate({**VALID_PAYLOADS[name][1], field: wrong})


def test_blank_optional_name_is_rejected_when_provided() -> None:
    with pytest.raises(ValidationError):
        ListStudentsArgs.model_validate({"name": "  "})


def test_missing_required_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        GetRoadmapArgs.model_validate({})


def test_optional_fields_default_to_none() -> None:
    assert ListStudentsArgs.model_validate({}).name is None
    sessions = ListSessionsArgs.model_validate({"student_id": "ST001"})
    assert sessions.status is None
    progress = GetProgressArgs.model_validate({"student_id": "ST001"})
    assert progress.from_ is None and progress.to is None


def test_null_optionals_are_accepted() -> None:
    sessions = ListSessionsArgs.model_validate({"student_id": "ST001", "status": None})
    assert sessions.status is None
    progress = GetProgressArgs.model_validate(
        {"student_id": "ST001", "from": None, "to": None}
    )
    assert progress.from_ is None and progress.to is None


def test_invalid_status_enum_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ListSessionsArgs.model_validate({"student_id": "ST001", "status": "weekly"})


def test_extra_fields_are_ignored_not_stored() -> None:
    instance = GetRoadmapArgs.model_validate(
        {"student_id": "ST001", "bogus": 1, "nested": {"x": 2}}
    )
    assert not hasattr(instance, "bogus")
    assert set(instance.model_fields_set) == {"student_id"}


def test_progress_from_alias_works_by_alias_and_by_name() -> None:
    by_alias = GetProgressArgs.model_validate(
        {"student_id": "ST001", "from": "2026-01-01", "to": "2026-02-01"}
    )
    assert by_alias.from_ == "2026-01-01"
    assert by_alias.to == "2026-02-01"
    by_name = GetProgressArgs.model_validate(
        {"student_id": "ST001", "from_": "2026-01-01"}
    )
    assert by_name.from_ == "2026-01-01"


def test_long_and_unicode_strings_are_accepted() -> None:
    long_text = "word " * 2000
    instance = LogFeedbackArgs.model_validate(
        {"student_id": "ST001", "text": long_text}
    )
    assert instance.text == long_text
    unicode_instance = ListStudentsArgs.model_validate({"name": "aarav — кириллица"})
    assert "кириллица" in unicode_instance.name

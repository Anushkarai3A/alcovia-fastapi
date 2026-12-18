"""Strict argument models, one per tool.

The base class rejects blank strings everywhere: an empty string is never
a meaningful value in this API (use ``null`` or omit the field instead),
so a model that sends ``""`` gets ``invalid_request`` rather than a
surprising empty result. Field descriptions double as the JSON Schema
text served by ``GET /tools``.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ToolArgs(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    @field_validator("*", mode="before")
    @classmethod
    def _reject_blank_strings(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            raise ValueError("must be a non-empty string")
        return value


class ListStudentsArgs(ToolArgs):
    name: str | None = Field(
        default=None,
        description="Optional case-insensitive substring to filter by "
        "student name, applied only within the students this caller may "
        "act for. Omit to list them all.",
    )


class GetRoadmapArgs(ToolArgs):
    student_id: str = Field(
        description="The student whose goals and milestones to return, "
        "e.g. ST001. Must be a student this caller may act for.",
    )


class ListSessionsArgs(ToolArgs):
    student_id: str = Field(
        description="The student whose sessions to list, e.g. ST001.",
    )
    status: Literal["upcoming", "past"] | None = Field(
        default=None,
        description="'upcoming' = scheduled sessions that have not started "
        "yet; 'past' = sessions that already started (including ones that "
        "were never marked completed). Omit for every session, including "
        "cancelled ones.",
    )


class GetProgressArgs(ToolArgs):
    student_id: str = Field(
        description="The student whose progress entries to return, e.g. ST001.",
    )
    from_: str | None = Field(
        default=None,
        alias="from",
        description="Inclusive start date in YYYY-MM-DD format. Omit for "
        "no lower bound.",
    )
    to: str | None = Field(
        default=None,
        description="Inclusive end date in YYYY-MM-DD format. Omit for no upper bound.",
    )


class SearchFaqsArgs(ToolArgs):
    query: str = Field(
        description="Natural-language question or keywords, e.g. 'how long "
        "is a mentor session'. The best-matching FAQ comes first; an empty "
        "result list means nothing matched.",
    )


class RescheduleSessionArgs(ToolArgs):
    session_id: str = Field(
        description="The session to move, e.g. S001. Only scheduled "
        "sessions can be rescheduled.",
    )
    new_datetime: str = Field(
        description="New start time as an ISO 8601 datetime WITH a "
        "timezone offset, e.g. 2026-12-28T17:30:00+05:30. Must be in the "
        "future.",
    )


class EscalateToCoachArgs(ToolArgs):
    student_id: str = Field(
        description="The student the escalation is about, e.g. ST001.",
    )
    reason: str = Field(
        description="Short reason category, e.g. mentor_change, scheduling, wellbeing.",
    )
    summary: str = Field(
        description="Human-readable detail for the coach. Stored with the "
        "task but not returned in the response.",
    )


class LogFeedbackArgs(ToolArgs):
    student_id: str = Field(
        description="The student the feedback concerns, e.g. ST001.",
    )
    text: str = Field(
        description="The feedback or complaint text to record verbatim.",
    )

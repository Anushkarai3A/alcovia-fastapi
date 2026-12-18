"""The ``GET /tools`` catalog: what a model reads to decide which tool
to call.

Schemas are generated from the live Pydantic argument models so the
advertised contract can never drift from the implemented validation.
Descriptions are written for that model reader: when to call, what each
argument means, what comes back, and what each error code signals.
"""

from __future__ import annotations

from typing import Any

from .tool_dispatcher import TOOL_ARGS

DESCRIPTIONS: dict[str, str] = {
    "list_students": (
        "List the students this caller is allowed to act for, optionally "
        "filtered by a name substring (case-insensitive). Call this first "
        "to discover valid student_id values for the current caller: a "
        "teen sees only themselves, a parent sees their linked children, a "
        "coach sees their assigned caseload. Returns students[] with "
        "student_id, name, grade, coach_id and status. An empty list means "
        "no visible student matched the filter. Errors: invalid_request "
        "(malformed caller identity or arguments), forbidden (caller_id "
        "does not match an account of the given role)."
    ),
    "get_roadmap": (
        "Return the goals and milestones for one student: goal_id, title "
        "and milestones with milestone_id, title, status (done, "
        "in_progress, not_started) and due_date. Use list_students first "
        "if you do not know a valid student_id for this caller. Errors: "
        "not_found (no such student, or the student has no roadmap yet — "
        "say so rather than guessing), forbidden (student exists but is "
        "not linked to this caller), invalid_request (missing student_id)."
    ),
    "list_sessions": (
        "List one student's mentor sessions sorted by start time, earliest "
        "first. Each session has session_id, student_id, type, "
        "mentor_name, start, duration_min, status (scheduled, completed, "
        "cancelled) and summary (the family-visible note, null when "
        "absent). status='upcoming' returns scheduled sessions not yet "
        "started; status='past' returns sessions that already started; "
        "omit status for everything including cancelled sessions. "
        "Internal staff notes are never returned. Errors: not_found, "
        "forbidden, invalid_request (unknown status value)."
    ),
    "get_progress": (
        "Return dated progress entries for one student, earliest first, "
        "each with log_id, student_id, date (YYYY-MM-DD) and text. from "
        "and to are optional inclusive date bounds; supply only from or "
        "only to for open-ended ranges. An empty entries list means no "
        "entry falls in that range. Errors: not_found, forbidden, "
        "invalid_request (missing student_id, malformed date, or from "
        "after to)."
    ),
    "search_faqs": (
        "Search the programme FAQ by natural-language query or keywords. "
        "Results are ranked best-match first, each with faq_id, question, "
        "answer and updated_at; where two entries answer the same "
        "question the newer one ranks first. Coaches additionally see "
        "staff-only (internal) FAQs; teens and parents never do. An empty "
        "results list means nothing matched — report that honestly instead "
        "of inventing an answer. Errors: invalid_request (missing or "
        "blank query, bad caller)."
    ),
    "reschedule_session": (
        "Move an existing scheduled session to a new time. The caller must "
        "be the teen's own session, a linked parent, or the assigned "
        "coach. On success the change is permanent: later list_sessions "
        "calls return the new start time, which is echoed exactly as "
        "supplied. Errors: not_found (no such session_id), forbidden "
        "(session belongs to a student this caller cannot act for), "
        "invalid_request (session is completed or cancelled, or "
        "new_datetime is malformed or not in the future), "
        "needs_clarification (new_datetime has no timezone offset — ask "
        "the user which timezone they mean). Refused calls change nothing."
    ),
    "escalate_to_coach": (
        "Create a task for the student's guidance coach. Requires "
        "student_id this caller may act for, a short reason category "
        "(e.g. mentor_change) and a human-readable summary for the coach "
        "(stored but not echoed). Returns task with task_id, student_id, "
        "coach_id (the student's assigned coach) and reason. Errors: "
        "not_found, forbidden, invalid_request (missing fields)."
    ),
    "log_feedback": (
        "Record feedback or a complaint about a student's experience "
        "(workshop pacing, app issues, anything the programme should "
        "hear). Returns feedback with feedback_id and student_id; the "
        "text itself is stored with the action log but not echoed. Errors: "
        "not_found (unknown student), forbidden (student not linked to "
        "this caller), invalid_request (missing or blank text)."
    ),
}

_TOOL_ORDER = [
    "list_students",
    "get_roadmap",
    "list_sessions",
    "get_progress",
    "search_faqs",
    "reschedule_session",
    "escalate_to_coach",
    "log_feedback",
]


def _strip_titles(value: Any) -> Any:
    """Remove Pydantic's auto-generated titles — noise for the reader."""
    if isinstance(value, dict):
        return {
            key: _strip_titles(item) for key, item in value.items() if key != "title"
        }
    if isinstance(value, list):
        return [_strip_titles(item) for item in value]
    return value


def _argument_schema(tool_name: str) -> dict[str, Any]:
    schema = TOOL_ARGS[tool_name].model_json_schema()
    schema = _strip_titles(schema)
    schema["additionalProperties"] = False
    schema["type"] = "object"
    return schema


def build_tool_catalog() -> list[dict[str, Any]]:
    """One entry per tool: name, model-facing description and the JSON
    Schema of its arguments (mirrored as both ``parameters`` and
    ``arguments``)."""
    catalog: list[dict[str, Any]] = []
    for tool_name in _TOOL_ORDER:
        schema = _argument_schema(tool_name)
        catalog.append(
            {
                "name": tool_name,
                "description": DESCRIPTIONS[tool_name],
                "parameters": schema,
                "arguments": schema,
            }
        )
    return catalog

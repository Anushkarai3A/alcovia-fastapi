"""Response shaping: allowlists by construction.

Raw dataset records are never returned to callers. Each function below
copies only the fields the assignment's sample responses expose, so a
newly added private field in the data (a phone number, an internal note)
cannot leak by accident.
"""

from __future__ import annotations

from typing import Any


def student_summary(record: dict[str, Any]) -> dict[str, Any]:
    """The student fields visible in ``list_students``."""
    return {
        "student_id": record["student_id"],
        "name": record["name"],
        "grade": record["grade"],
        "coach_id": record["coach_id"],
        "status": record["status"],
    }


def session_output(record: dict[str, Any]) -> dict[str, Any]:
    """A session as families and coaches see it.

    ``summary_for_family`` is exposed as ``summary`` (empty becomes
    ``null``); ``internal_note`` and ``mentor_id`` are never included.
    """
    return {
        "session_id": record["session_id"],
        "student_id": record["student_id"],
        "type": record["type"],
        "mentor_name": record["mentor_name"],
        "start": record["start"],
        "duration_min": record["duration_min"],
        "status": record["status"],
        "summary": record["summary_for_family"] or None,
    }


def roadmap_output(record: dict[str, Any]) -> dict[str, Any]:
    """A roadmap with only goal and milestone fields exposed."""
    return {
        "student_id": record["student_id"],
        "updated_at": record["updated_at"],
        "goals": [
            {
                "goal_id": goal["goal_id"],
                "title": goal["title"],
                "milestones": [
                    {
                        "milestone_id": milestone["milestone_id"],
                        "title": milestone["title"],
                        "status": milestone["status"],
                        "due_date": milestone["due_date"],
                    }
                    for milestone in goal["milestones"]
                ],
            }
            for goal in record["goals"]
        ],
    }


def progress_entry(record: dict[str, Any]) -> dict[str, Any]:
    """A progress entry; ``logged_by`` is deliberately not exposed."""
    return {
        "log_id": record["log_id"],
        "student_id": record["student_id"],
        "date": record["date"],
        "text": record["text"],
    }


def faq_output(record: dict[str, Any]) -> dict[str, Any]:
    """An FAQ entry as returned by ``search_faqs``."""
    return {
        "faq_id": record["faq_id"],
        "question": record["question"],
        "answer": record["answer"],
        "updated_at": record["updated_at"],
    }

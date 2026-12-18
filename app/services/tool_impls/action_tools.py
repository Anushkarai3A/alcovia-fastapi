"""The three action tools: reschedule, escalate, feedback.

Every successful call is persisted (sessions working copy) and appended
to ``actions_log.jsonl`` with the application clock's timestamp.
Refused calls write nothing — an action that should not happen leaves no
trace, exactly as specified.
"""

from __future__ import annotations

from typing import Any

from ...core import clock, parsing
from ...core.errors import AppError, ErrorCode
from ...core.permissions import CallerContext, require_access
from ...repositories import dataset
from ...schemas.tool_args import (
    EscalateToCoachArgs,
    LogFeedbackArgs,
    RescheduleSessionArgs,
)
from .. import serializers


def reschedule_session(
    ctx: CallerContext, args: RescheduleSessionArgs
) -> dict[str, Any]:
    session = dataset.session_by_id(args.session_id)
    if session is None:
        raise AppError(
            ErrorCode.NOT_FOUND,
            f"No session exists with id '{args.session_id}'.",
        )
    require_access(ctx, session["student_id"])

    if session["status"] != "scheduled":
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            f"Session {session['session_id']} is {session['status']} and "
            "cannot be rescheduled. Ask the coach to book a new session.",
        )

    new_start = parsing.parse_datetime_arg(args.new_datetime, "new_datetime")
    if new_start <= clock.now():
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            "new_datetime must be in the future.",
        )

    records = dataset.sessions()
    for record in records:
        if record["session_id"] == session["session_id"]:
            record["start"] = args.new_datetime
            break
    dataset.save_sessions(records)

    updated = dataset.session_by_id(session["session_id"])
    dataset.append_action(
        {
            "tool": "reschedule_session",
            "caller_id": ctx.caller_id,
            "role": ctx.role,
            "args": {
                "session_id": args.session_id,
                "new_datetime": args.new_datetime,
            },
            "result": {
                "session_id": updated["session_id"],
                "start": updated["start"],
            },
            "at": clock.now().isoformat(),
        }
    )
    return {"session": serializers.session_output(updated)}


def escalate_to_coach(ctx: CallerContext, args: EscalateToCoachArgs) -> dict[str, Any]:
    student_id = require_access(ctx, args.student_id)
    student = dataset.student_by_id(student_id)
    task = {
        "task_id": f"T-{dataset.action_count('escalate_to_coach') + 1:04d}",
        "student_id": student_id,
        "coach_id": student["coach_id"],
        "reason": args.reason,
    }
    dataset.append_action(
        {
            "tool": "escalate_to_coach",
            "caller_id": ctx.caller_id,
            "role": ctx.role,
            "args": {
                "student_id": student_id,
                "reason": args.reason,
                "summary": args.summary,
            },
            "result": {"task_id": task["task_id"]},
            "at": clock.now().isoformat(),
        }
    )
    return {"task": task}


def log_feedback(ctx: CallerContext, args: LogFeedbackArgs) -> dict[str, Any]:
    student_id = require_access(ctx, args.student_id)
    feedback = {
        "feedback_id": f"FB-{dataset.action_count('log_feedback') + 1:04d}",
        "student_id": student_id,
    }
    dataset.append_action(
        {
            "tool": "log_feedback",
            "caller_id": ctx.caller_id,
            "role": ctx.role,
            "args": {"student_id": student_id, "text": args.text},
            "result": {"feedback_id": feedback["feedback_id"]},
            "at": clock.now().isoformat(),
        }
    )
    return {"feedback": feedback}

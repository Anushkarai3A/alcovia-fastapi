"""Tool registry and dispatch.

``TOOL_ARGS`` holds the argument model for every tool the assignment
defines (eight); ``TOOL_HANDLERS`` maps the implemented tools to their
service functions. Dispatch order is deliberate: validate the envelope,
reject unknown tool names, authenticate the caller, validate arguments,
then run the tool — authorisation never happens after data access.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ValidationError

from ..core.errors import AppError, ErrorCode
from ..core.permissions import resolve_caller
from ..schemas.envelope import ToolCallRequest, format_validation_error
from ..schemas.tool_args import (
    EscalateToCoachArgs,
    GetProgressArgs,
    GetRoadmapArgs,
    ListSessionsArgs,
    ListStudentsArgs,
    LogFeedbackArgs,
    RescheduleSessionArgs,
    SearchFaqsArgs,
)
from .tool_impls import action_tools, read_tools

Handler = Callable[..., dict[str, Any]]

TOOL_ARGS: dict[str, type[BaseModel]] = {
    "list_students": ListStudentsArgs,
    "get_roadmap": GetRoadmapArgs,
    "list_sessions": ListSessionsArgs,
    "get_progress": GetProgressArgs,
    "search_faqs": SearchFaqsArgs,
    "reschedule_session": RescheduleSessionArgs,
    "escalate_to_coach": EscalateToCoachArgs,
    "log_feedback": LogFeedbackArgs,
}

TOOL_HANDLERS: dict[str, Handler] = {
    "list_students": read_tools.list_students,
    "get_roadmap": read_tools.get_roadmap,
    "list_sessions": read_tools.list_sessions,
    "get_progress": read_tools.get_progress,
    "search_faqs": read_tools.search_faqs,
    "reschedule_session": action_tools.reschedule_session,
    "escalate_to_coach": action_tools.escalate_to_coach,
    "log_feedback": action_tools.log_feedback,
}


def call_tool(tool_name: str, request: ToolCallRequest) -> dict[str, Any]:
    """Run one tool and return its ``data`` payload."""
    handler = TOOL_HANDLERS.get(tool_name)
    if handler is None:
        available = ", ".join(sorted(TOOL_HANDLERS))
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            f"Unknown tool '{tool_name}'. Available tools: {available}.",
            http_status=404,
        )

    ctx = resolve_caller(request.caller_id, request.role)

    try:
        args = TOOL_ARGS[tool_name].model_validate(request.args_dict())
    except ValidationError as exc:
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            format_validation_error(exc, prefix=f"Invalid arguments for {tool_name}"),
        ) from exc

    return handler(ctx, args)

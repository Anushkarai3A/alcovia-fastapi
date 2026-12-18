"""Unit tests for the dispatch pipeline order.

The dispatcher's contract is *ordering*: unknown tool is rejected before
authentication, authentication before argument validation, argument
validation before the handler runs. These tests prove each gate fires
first, without HTTP.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.errors import AppError, ErrorCode
from app.schemas.envelope import ToolCallRequest
from app.services.tool_dispatcher import call_tool


def _request(
    caller_id: str = "P001", role: str = "parent", args: dict | None = None
) -> ToolCallRequest:
    return ToolCallRequest.from_payload(
        {"caller_id": caller_id, "role": role, "args": args or {}}
    )


def test_unknown_tool_is_rejected_before_authentication() -> None:
    # Role/caller are garbage; if authentication ran first we would see
    # invalid_request for the role, not a 404 unknown-tool error.
    request = ToolCallRequest.from_payload(
        {"caller_id": "", "role": "bogus", "args": {}}
    )
    with pytest.raises(AppError) as exc:
        call_tool("definitely_not_a_tool", request)
    assert exc.value.http_status == 404
    assert exc.value.code is ErrorCode.INVALID_REQUEST
    assert "Unknown tool" in exc.value.message


def test_authentication_runs_before_argument_validation() -> None:
    # Unknown parent + missing required arg: the caller error must win,
    # otherwise the response would reveal argument requirements to an
    # unauthenticated caller.
    request = _request(caller_id="P999", args={})
    with pytest.raises(AppError) as exc:
        call_tool("get_roadmap", request)
    assert exc.value.code is ErrorCode.FORBIDDEN


def test_argument_validation_runs_before_the_handler() -> None:
    request = _request(args={})  # student_id missing
    with pytest.raises(AppError) as exc:
        call_tool("get_roadmap", request)
    assert exc.value.code is ErrorCode.INVALID_REQUEST
    assert "get_roadmap" in exc.value.message


def test_blank_argument_is_rejected_before_the_handler() -> None:
    request = _request(args={"student_id": "   "})
    with pytest.raises(AppError) as exc:
        call_tool("get_roadmap", request)
    assert exc.value.code is ErrorCode.INVALID_REQUEST


def test_happy_path_returns_data_payload(isolated_env: Path) -> None:
    data = call_tool("list_students", _request())
    assert [s["student_id"] for s in data["students"]] == ["ST001"]


def test_unknown_tool_message_lists_available_tools() -> None:
    request = _request()
    with pytest.raises(AppError) as exc:
        call_tool("nope", request)
    for name in ("list_students", "search_faqs", "log_feedback"):
        assert name in exc.value.message

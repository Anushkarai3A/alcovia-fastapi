"""Unit tests for the tool registry."""

from __future__ import annotations

from app.services.tool_dispatcher import TOOL_ARGS, TOOL_HANDLERS

EXPECTED_TOOLS = {
    "list_students",
    "get_roadmap",
    "list_sessions",
    "get_progress",
    "search_faqs",
    "reschedule_session",
    "escalate_to_coach",
    "log_feedback",
}


def test_all_eight_tools_have_argument_models() -> None:
    assert set(TOOL_ARGS) == EXPECTED_TOOLS


def test_all_eight_tools_have_handlers() -> None:
    assert set(TOOL_HANDLERS) == EXPECTED_TOOLS


def test_every_handler_has_an_argument_model() -> None:
    assert set(TOOL_HANDLERS) <= set(TOOL_ARGS)

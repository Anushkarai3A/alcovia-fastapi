"""Unit tests for the tool-call envelope and Pydantic error formatting."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.errors import AppError, ErrorCode
from app.schemas.envelope import ToolCallRequest, format_validation_error
from app.schemas.tool_args import GetRoadmapArgs


def _valid_payload() -> dict:
    return {"caller_id": "P001", "role": "parent", "args": {"student_id": "ST001"}}


def test_valid_payload_round_trips() -> None:
    request = ToolCallRequest.from_payload(_valid_payload())
    assert request.caller_id == "P001"
    assert request.role == "parent"
    assert request.args == {"student_id": "ST001"}


@pytest.mark.parametrize("payload", [None, [], "P001", 7])
def test_non_object_payload_is_invalid_request(payload: object) -> None:
    with pytest.raises(AppError) as exc:
        ToolCallRequest.from_payload(payload)
    assert exc.value.code is ErrorCode.INVALID_REQUEST
    assert exc.value.http_status == 200


def test_missing_role_message_names_the_field() -> None:
    with pytest.raises(AppError) as exc:
        ToolCallRequest.from_payload({"caller_id": "P001"})
    assert "role" in exc.value.message


def test_missing_caller_id_message_names_the_field() -> None:
    with pytest.raises(AppError) as exc:
        ToolCallRequest.from_payload({"role": "parent"})
    assert "caller_id" in exc.value.message


def test_extra_top_level_keys_are_ignored() -> None:
    payload = {**_valid_payload(), "session_token": "abc", "extra": 1}
    request = ToolCallRequest.from_payload(payload)
    assert request.caller_id == "P001"
    assert not hasattr(request, "session_token")


def test_non_dict_args_is_invalid_request() -> None:
    with pytest.raises(AppError) as exc:
        ToolCallRequest.from_payload(
            {"caller_id": "P001", "role": "parent", "args": "not-a-dict"}
        )
    assert exc.value.code is ErrorCode.INVALID_REQUEST


def test_args_dict_defaults_to_empty_when_omitted() -> None:
    request = ToolCallRequest.from_payload({"caller_id": "P001", "role": "parent"})
    assert request.args is None
    assert request.args_dict() == {}


def test_args_dict_returns_supplied_args() -> None:
    request = ToolCallRequest.from_payload(_valid_payload())
    assert request.args_dict() == {"student_id": "ST001"}


def test_format_validation_error_joins_multiple_errors() -> None:
    with pytest.raises(ValidationError) as exc_info:
        GetRoadmapArgs.model_validate({})
    message = format_validation_error(exc_info.value)
    assert message.startswith("Invalid request: ")
    assert "student_id" in message


def test_format_validation_error_uses_custom_prefix() -> None:
    with pytest.raises(ValidationError) as exc_info:
        GetRoadmapArgs.model_validate({})
    message = format_validation_error(
        exc_info.value, prefix="Invalid arguments for get_roadmap"
    )
    assert message.startswith("Invalid arguments for get_roadmap: ")

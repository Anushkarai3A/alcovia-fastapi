"""The tool-call envelope shared by all eight tools."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from ..core.errors import AppError, ErrorCode


def format_validation_error(
    exc: ValidationError, prefix: str = "Invalid request"
) -> str:
    """Turn Pydantic errors into one model-readable sentence."""
    parts: list[str] = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"])
        parts.append(f"{location}: {error['msg']}" if location else error["msg"])
    return f"{prefix}: " + "; ".join(parts)


class ToolCallRequest(BaseModel):
    """``{caller_id, role, args}`` as it arrives from the assistant."""

    model_config = ConfigDict(extra="ignore")

    caller_id: str
    role: str
    args: dict[str, Any] | None = None

    @classmethod
    def from_payload(cls, payload: Any) -> ToolCallRequest:
        """Validate a raw JSON body, converting every failure into the
        assignment's ``invalid_request`` envelope (never FastAPI's
        ``{"detail": ...}`` shape)."""
        if not isinstance(payload, dict):
            raise AppError(
                ErrorCode.INVALID_REQUEST,
                "Request body must be a JSON object with 'caller_id', "
                "'role' and 'args'.",
            )
        try:
            return cls.model_validate(payload)
        except ValidationError as exc:
            raise AppError(
                ErrorCode.INVALID_REQUEST, format_validation_error(exc)
            ) from exc

    def args_dict(self) -> dict[str, Any]:
        return self.args if self.args is not None else {}

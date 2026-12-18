"""Error types shared by every layer.

``AppError`` is the only failure signal services raise for request-level
problems; the API layer converts it into the ``{ok: false, error: ...}``
envelope. ``DataError`` signals a server-side data fault and is reported
as an HTTP 500 with a generic message.
"""

from __future__ import annotations

from enum import Enum


class ErrorCode(str, Enum):
    """The error codes defined by the assignment contract."""

    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    INVALID_REQUEST = "invalid_request"
    NEEDS_CLARIFICATION = "needs_clarification"


class AppError(Exception):
    """A request-level failure the caller/model must see.

    ``http_status`` is 200 for ordinary tool refusals (the body is the
    contract defined by the assignment) and 404 for an unknown tool.
    """

    def __init__(self, code: ErrorCode, message: str, http_status: int = 200) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


class DataError(Exception):
    """A server-side data fault (missing file, malformed JSON, I/O error)."""

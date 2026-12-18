"""Centralised authorisation.

Every tool call flows through :func:`resolve_caller` to establish who is
calling and which students they may act for, then through
:func:`require_access` before any student-scoped record is read or
modified. Nothing else in the codebase is allowed to decide visibility.

The rules implemented here:

- ``role`` must be one of ``teen``, ``parent``, ``coach`` and the
  ``caller_id`` must exist as an account of that role, otherwise the
  caller cannot be authenticated (``invalid_request`` for malformed
  identity, ``forbidden`` for an unknown/mismatched account);
- a teen may only ever act for themselves;
- a parent may only act for the students linked to their parent record;
- a coach may only act for the students assigned to their coach record;
- an unknown ``student_id`` is ``not_found``; a known student the caller
  cannot reach is ``forbidden`` (existence of opaque ids is not treated
  as sensitive, but no field of an unreachable record is ever returned).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..repositories import dataset
from .errors import AppError, ErrorCode

ROLES = ("teen", "parent", "coach")


@dataclass(frozen=True)
class CallerContext:
    """An authenticated caller and the students they may act for."""

    role: str
    caller_id: str
    student_ids: frozenset[str]

    def can_access(self, student_id: str) -> bool:
        wanted = student_id.casefold()
        return any(known.casefold() == wanted for known in self.student_ids)


def resolve_caller(caller_id: Any, role: Any) -> CallerContext:
    """Validate the supplied identity and build its access context.

    Raises ``AppError`` with ``invalid_request`` when the identity fields
    are malformed and ``forbidden`` when no such account exists for the
    claimed role.
    """
    if not isinstance(role, str) or role not in ROLES:
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            "role must be one of: teen, parent, coach.",
        )
    if not isinstance(caller_id, str) or not caller_id.strip():
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            "caller_id is required and must be a non-empty string.",
        )

    if role == "teen":
        record = dataset.student_by_id(caller_id)
        if record is None:
            raise AppError(
                ErrorCode.FORBIDDEN,
                "caller_id does not match a student account.",
            )
        student_id = record["student_id"]
        return CallerContext(
            role="teen", caller_id=student_id, student_ids=frozenset({student_id})
        )

    if role == "parent":
        record = dataset.parent_by_id(caller_id)
        if record is None:
            raise AppError(
                ErrorCode.FORBIDDEN,
                "caller_id does not match a parent account.",
            )
        linked = record.get("student_ids", [])
        student_ids = frozenset(item for item in linked if isinstance(item, str))
        return CallerContext(
            role="parent", caller_id=record["parent_id"], student_ids=student_ids
        )

    record = dataset.coach_by_id(caller_id)
    if record is None:
        raise AppError(
            ErrorCode.FORBIDDEN,
            "caller_id does not match a coach account.",
        )
    linked = record.get("student_ids", [])
    student_ids = frozenset(item for item in linked if isinstance(item, str))
    return CallerContext(
        role="coach", caller_id=record["coach_id"], student_ids=student_ids
    )


def require_access(ctx: CallerContext, student_id: Any) -> str:
    """Check that ``ctx`` may act for ``student_id``.

    Returns the canonical (as-stored) student id so downstream code never
    has to worry about case variants. Raises ``AppError``:
    ``invalid_request`` for a missing id, ``not_found`` for an unknown
    student, ``forbidden`` for a student outside the caller's scope.
    """
    if not isinstance(student_id, str) or not student_id.strip():
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            "student_id is required and must be a non-empty string.",
        )
    record = dataset.student_by_id(student_id)
    if record is None:
        raise AppError(
            ErrorCode.NOT_FOUND,
            f"No student exists with id '{student_id}'.",
        )
    canonical = record["student_id"]
    if not ctx.can_access(canonical):
        raise AppError(
            ErrorCode.FORBIDDEN,
            "The caller is not permitted to view or act for this student.",
        )
    return canonical

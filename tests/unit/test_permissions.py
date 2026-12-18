"""Security tests for the authorisation core.

These encode the assignment's privacy rule: a caller only ever gets what
they would be allowed to see in the real app. Every cross-family,
cross-role and unknown-identity case is covered here before any HTTP
route exists, so the rules cannot be bypassed later.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from app.core.errors import AppError, ErrorCode
from app.core.permissions import CallerContext, require_access, resolve_caller

# ---------------------------------------------------------------------------
# resolve_caller: identity validation
# ---------------------------------------------------------------------------


def test_teen_resolves_to_self_only(isolated_env: Path) -> None:
    ctx = resolve_caller("ST001", "teen")
    assert ctx.role == "teen"
    assert ctx.caller_id == "ST001"
    assert ctx.student_ids == frozenset({"ST001"})


def test_teen_lookup_is_case_insensitive(isolated_env: Path) -> None:
    ctx = resolve_caller("st001", "teen")
    assert ctx.caller_id == "ST001"
    assert ctx.student_ids == frozenset({"ST001"})


def test_parent_sees_only_linked_students(isolated_env: Path) -> None:
    assert resolve_caller("P001", "parent").student_ids == frozenset({"ST001"})
    assert resolve_caller("P004", "parent").student_ids == frozenset({"ST005", "ST006"})
    assert resolve_caller("P006", "parent").student_ids == frozenset({"ST008"})
    assert resolve_caller("P007", "parent").student_ids == frozenset({"ST008"})


def test_coach_sees_only_assigned_students(isolated_env: Path) -> None:
    ctx = resolve_caller("C01", "coach")
    assert ctx.student_ids == frozenset({"ST001", "ST002", "ST005", "ST008", "ST012"})
    assert resolve_caller("C03", "coach").caller_id == "C03"


def test_unknown_student_caller_is_forbidden(isolated_env: Path) -> None:
    with pytest.raises(AppError) as exc:
        resolve_caller("ST999", "teen")
    assert exc.value.code is ErrorCode.FORBIDDEN


def test_unknown_parent_caller_is_forbidden(isolated_env: Path) -> None:
    with pytest.raises(AppError) as exc:
        resolve_caller("P999", "parent")
    assert exc.value.code is ErrorCode.FORBIDDEN


def test_unknown_coach_caller_is_forbidden(isolated_env: Path) -> None:
    with pytest.raises(AppError) as exc:
        resolve_caller("C99", "coach")
    assert exc.value.code is ErrorCode.FORBIDDEN


def test_role_and_id_must_belong_together(isolated_env: Path) -> None:
    # A parent id claimed with the teen role is not an authenticated teen.
    with pytest.raises(AppError) as exc:
        resolve_caller("P001", "teen")
    assert exc.value.code is ErrorCode.FORBIDDEN
    with pytest.raises(AppError) as exc:
        resolve_caller("ST001", "parent")
    assert exc.value.code is ErrorCode.FORBIDDEN
    with pytest.raises(AppError) as exc:
        resolve_caller("C01", "parent")
    assert exc.value.code is ErrorCode.FORBIDDEN


@pytest.mark.parametrize("role", ["admin", "TEEN", " Parent", "", None, 7])
def test_invalid_role_is_invalid_request(isolated_env: Path, role: object) -> None:
    with pytest.raises(AppError) as exc:
        resolve_caller("P001", role)
    assert exc.value.code is ErrorCode.INVALID_REQUEST


@pytest.mark.parametrize("caller_id", ["", "   ", None, 7, b"ST001"])
def test_missing_or_malformed_caller_id(isolated_env: Path, caller_id: object) -> None:
    with pytest.raises(AppError) as exc:
        resolve_caller(caller_id, "parent")
    assert exc.value.code is ErrorCode.INVALID_REQUEST


# ---------------------------------------------------------------------------
# require_access: resource-level authorisation
# ---------------------------------------------------------------------------


def test_parent_can_access_own_child(isolated_env: Path) -> None:
    ctx = resolve_caller("P001", "parent")
    assert require_access(ctx, "ST001") == "ST001"


def test_parent_cannot_access_another_family(isolated_env: Path) -> None:
    ctx = resolve_caller("P001", "parent")
    with pytest.raises(AppError) as exc:
        require_access(ctx, "ST002")
    assert exc.value.code is ErrorCode.FORBIDDEN


def test_parent_with_two_children_can_access_both(isolated_env: Path) -> None:
    ctx = resolve_caller("P004", "parent")
    assert require_access(ctx, "ST005") == "ST005"
    assert require_access(ctx, "ST006") == "ST006"


def test_both_parents_of_shared_child_can_access(isolated_env: Path) -> None:
    assert require_access(resolve_caller("P006", "parent"), "ST008") == "ST008"
    assert require_access(resolve_caller("P007", "parent"), "ST008") == "ST008"


def test_teen_cannot_access_another_student(isolated_env: Path) -> None:
    ctx = resolve_caller("ST001", "teen")
    with pytest.raises(AppError) as exc:
        require_access(ctx, "ST002")
    assert exc.value.code is ErrorCode.FORBIDDEN
    with pytest.raises(AppError) as exc:
        require_access(ctx, "ST010")
    assert exc.value.code is ErrorCode.FORBIDDEN


def test_coach_cannot_access_unassigned_student(isolated_env: Path) -> None:
    ctx = resolve_caller("C01", "coach")
    with pytest.raises(AppError) as exc:
        require_access(ctx, "ST003")  # belongs to C02
    assert exc.value.code is ErrorCode.FORBIDDEN
    assert require_access(ctx, "ST012") == "ST012"


def test_unknown_student_is_not_found_not_forbidden(isolated_env: Path) -> None:
    ctx = resolve_caller("P001", "parent")
    with pytest.raises(AppError) as exc:
        require_access(ctx, "ST999")
    assert exc.value.code is ErrorCode.NOT_FOUND


def test_require_access_returns_canonical_id(isolated_env: Path) -> None:
    ctx = resolve_caller("P001", "parent")
    assert require_access(ctx, "st001") == "ST001"


@pytest.mark.parametrize("student_id", ["", "   ", None, 12, b"ST001"])
def test_require_access_rejects_malformed_ids(
    isolated_env: Path, student_id: object
) -> None:
    ctx = resolve_caller("P001", "parent")
    with pytest.raises(AppError) as exc:
        require_access(ctx, student_id)
    assert exc.value.code is ErrorCode.INVALID_REQUEST


def test_error_messages_do_not_leak_record_data(isolated_env: Path) -> None:
    ctx = resolve_caller("P001", "parent")
    with pytest.raises(AppError) as exc:
        require_access(ctx, "ST002")
    message = exc.value.message
    assert "Diya" not in message
    assert "Kapoor" not in message
    assert "@example.com" not in message


def test_context_is_immutable(isolated_env: Path) -> None:
    ctx = resolve_caller("P001", "parent")
    with pytest.raises(FrozenInstanceError):
        ctx.student_ids = frozenset({"ST002"})  # type: ignore[misc]
    assert isinstance(ctx, CallerContext)

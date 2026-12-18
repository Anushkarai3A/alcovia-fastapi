"""The five read-only tools.

Each function receives an authenticated ``CallerContext`` and its typed
arguments, and returns the ``data`` part of the envelope. Permissions
are checked *before* any record is fetched; outputs always go through
the allowlist serialisers.
"""

from __future__ import annotations

from typing import Any

from ...core import clock, parsing
from ...core.errors import AppError, ErrorCode
from ...core.permissions import CallerContext, require_access
from ...repositories import dataset
from ...schemas.tool_args import (
    GetProgressArgs,
    GetRoadmapArgs,
    ListSessionsArgs,
    ListStudentsArgs,
    SearchFaqsArgs,
)
from .. import serializers


def list_students(ctx: CallerContext, args: ListStudentsArgs) -> dict[str, Any]:
    needle = args.name.strip().casefold() if args.name is not None else None
    students: list[dict[str, Any]] = []
    for record in dataset.students():
        if not ctx.can_access(record["student_id"]):
            continue
        if needle is not None and needle not in record["name"].casefold():
            continue
        students.append(serializers.student_summary(record))
    return {"students": students}


def get_roadmap(ctx: CallerContext, args: GetRoadmapArgs) -> dict[str, Any]:
    student_id = require_access(ctx, args.student_id)
    record = dataset.roadmap_by_student(student_id)
    if record is None:
        raise AppError(
            ErrorCode.NOT_FOUND,
            f"No roadmap exists for student '{student_id}'.",
        )
    return serializers.roadmap_output(record)


def list_sessions(ctx: CallerContext, args: ListSessionsArgs) -> dict[str, Any]:
    student_id = require_access(ctx, args.student_id)
    current = clock.now()
    matched: list[tuple[Any, dict[str, Any]]] = []
    for record in dataset.sessions():
        if record["student_id"].casefold() != student_id.casefold():
            continue
        start = parsing.parse_data_datetime(record["start"])
        if args.status == "upcoming":
            if not (record["status"] == "scheduled" and start >= current):
                continue
        elif args.status == "past" and not start < current:
            continue
        matched.append((start, record))
    matched.sort(key=lambda item: item[0])
    return {"sessions": [serializers.session_output(record) for _, record in matched]}


def get_progress(ctx: CallerContext, args: GetProgressArgs) -> dict[str, Any]:
    student_id = require_access(ctx, args.student_id)
    from_date = (
        parsing.parse_date_arg(args.from_, "from") if args.from_ is not None else None
    )
    to_date = parsing.parse_date_arg(args.to, "to") if args.to is not None else None
    if from_date is not None and to_date is not None and from_date > to_date:
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            "'from' must be on or before 'to'.",
        )

    matched: list[tuple[Any, dict[str, Any]]] = []
    for record in dataset.progress_logs():
        if record["student_id"].casefold() != student_id.casefold():
            continue
        entry_date = parsing.parse_data_date(record["date"])
        if from_date is not None and entry_date < from_date:
            continue
        if to_date is not None and entry_date > to_date:
            continue
        matched.append((entry_date, record))
    matched.sort(key=lambda item: item[0])

    entries: list[dict[str, Any]] = []
    for entry_date, record in matched:
        shaped = dict(record)
        shaped["date"] = entry_date.isoformat()
        shaped["student_id"] = student_id
        entries.append(serializers.progress_entry(shaped))
    return {"entries": entries}


def search_faqs(ctx: CallerContext, args: SearchFaqsArgs) -> dict[str, Any]:
    query = parsing.tokens(args.query)
    if not query:
        return {"results": []}

    matches: list[tuple[int, dict[str, Any]]] = []
    for record in dataset.faqs():
        if record.get("audience") == "internal" and ctx.role != "coach":
            continue
        score = 2 * len(query & parsing.tokens(record["question"]))
        score += len(query & parsing.tokens(record["answer"]))
        if score > 0:
            matches.append((score, record))

    # Stable sorts applied in reverse priority: score first, then the
    # newest answer for duplicate questions, then faq_id for determinism.
    matches.sort(key=lambda item: item[1]["faq_id"])
    matches.sort(key=lambda item: item[1]["updated_at"], reverse=True)
    matches.sort(key=lambda item: item[0], reverse=True)
    return {"results": [serializers.faq_output(record) for _, record in matches]}

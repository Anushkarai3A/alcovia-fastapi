"""POST /reset — wipe mutable state back to the pristine datasets."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter

from ...repositories import dataset

logger = logging.getLogger("alcovia.system")

router = APIRouter()


@router.post("/reset")
def reset() -> dict[str, Any]:
    """Delete the sessions working copy and truncate the action log, so
    the next call behaves exactly like the first one of the day. The
    pristine ``data/*.json`` files are never touched; calling this when
    nothing has changed is a no-op."""
    dataset.reset()
    logger.info("reset: runtime state cleared")
    return {"ok": True, "data": {"status": "reset"}}

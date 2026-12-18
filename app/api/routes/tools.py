"""POST /tools/{tool_name} — the single entry point for all eight tools."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Body

from ...schemas.envelope import ToolCallRequest
from ...services import catalog, tool_dispatcher

logger = logging.getLogger("alcovia.tools")

router = APIRouter()


@router.get("/tools")
def list_tools() -> dict[str, Any]:
    """Model-facing tool catalog: names, descriptions and argument JSON
    Schemas. Returned both inside ``data`` and at the top level so any
    consumer shape finds its ``tools`` array."""
    tools = catalog.build_tool_catalog()
    return {"ok": True, "data": {"tools": tools}, "tools": tools}


@router.post("/tools/{tool_name}")
def call_tool(tool_name: str, payload: Any = Body(default=None)) -> dict[str, Any]:
    """Invoke a tool and return ``{ok: true, data}`` or the error envelope."""
    request = ToolCallRequest.from_payload(payload)
    data = tool_dispatcher.call_tool(tool_name, request)
    logger.info(
        "tool=%s caller=%s role=%s ok=true", tool_name, request.caller_id, request.role
    )
    return {"ok": True, "data": data}

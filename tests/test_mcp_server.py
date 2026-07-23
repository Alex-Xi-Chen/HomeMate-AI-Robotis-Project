"""Tests for the MCP server (homemate/mcp/server.py).

No network, no subprocess: these exercise the plain async handler functions
build_server() wires up, not the stdio transport — that round trip was
verified manually with a real mcp.ClientSession against
`python -m homemate.mcp.server` (17 tools listed, call_tool dispatches and
returns structured content). `mcp` is an optional dependency; if it isn't
installed, these degrade to a no-op rather than failing, same pattern as
the GraphAgent/langgraph tests.
"""

from __future__ import annotations

import asyncio

from homemate.cognition.tools import TOOL_SCHEMAS


def test_mcp_list_tools_matches_tool_schemas() -> None:
    try:
        from mcp.server.lowlevel import Server  # noqa: F401
    except ImportError:
        return  # optional dependency not installed

    from homemate.mcp.server import build_server

    bundle = build_server()
    tools = asyncio.run(bundle.list_tools())

    assert len(tools) == len(TOOL_SCHEMAS) == 17
    got = {t.name: t.inputSchema for t in tools}
    for schema in TOOL_SCHEMAS:
        assert schema["name"] in got
        assert got[schema["name"]] == schema["input_schema"]


def test_mcp_call_tool_dispatches_against_the_wired_world() -> None:
    try:
        from mcp.server.lowlevel import Server  # noqa: F401
    except ImportError:
        return

    from homemate.mcp.server import build_server, build_world

    skills = build_world(seed=2)
    bundle = build_server(skills=skills)

    out = asyncio.run(bundle.call_tool("look_around", {}))
    assert out["ok"] is True
    assert out["robot_room"] == skills.robot_room()

    out2 = asyncio.run(bundle.call_tool("set_device",
                                         {"device_id": "lamp.bedroom", "action": "on"}))
    assert out2["ok"] is True
    assert skills.iot.get("lamp.bedroom").state["on"] is True


def test_mcp_call_tool_reports_unknown_tool_as_error_payload() -> None:
    try:
        from mcp.server.lowlevel import Server  # noqa: F401
    except ImportError:
        return

    from homemate.mcp.server import build_server

    bundle = build_server()
    out = asyncio.run(bundle.call_tool("not_a_real_tool", {}))
    assert out["ok"] is False
    assert "unknown tool" in out["error"]

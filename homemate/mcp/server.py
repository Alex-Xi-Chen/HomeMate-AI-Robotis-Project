"""Standard MCP server exposing HomeMate's 17 robot tools.

Reuses the exact same ``TOOL_SCHEMAS`` + ``dispatch_tool`` path that the
Claude/OpenAI/LangGraph/MockLLM agents in ``homemate/cognition/`` already
share (see ``cognition/tools.py``) — this module is a thin protocol
adapter, not a second implementation of the tool surface. Any tool added to
``TOOL_SCHEMAS`` shows up here automatically; there is nothing to keep in
sync by hand.

The server drives one persistent simulated world (apartment, robot, owner,
IoT devices) for the lifetime of the process — an MCP client is an operator
of that one robot, the same role the Pygame UI or MockLLM plays. State does
not survive a server restart.

Run with::

    python -m homemate.mcp.server

and point any MCP client at it over stdio (e.g. Claude Code:
``claude mcp add homemate -- python -m homemate.mcp.server``, or a
``claude_desktop_config.json`` entry with the same command).

Requires the optional ``mcp`` package (lazy-imported everywhere below, per
project convention — importing this module without ``mcp`` installed is
safe; only ``build_server()``/``main()`` need it).
"""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from ..action.skills import Skills
from ..cognition.tools import TOOL_SCHEMAS, dispatch_tool
from ..perception.emotion import MockEmotionDetector
from ..world.apartment import Apartment
from ..world.entities import Owner, Robot, place_in_room
from ..world.iot import IoTNetwork


def build_world(seed: int = 0) -> Skills:
    """A fresh simulated apartment + robot + owner + IoT network + mock
    webcam, matching the world every other entry point (Pygame UI, CLI
    demo, eval runner) builds — just with no scenario/UI attached."""
    rng = random.Random(seed)
    apt = Apartment()
    robot = Robot(0, 0)
    owner = Owner(0, 0)
    place_in_room(robot, apt, "living_room", rng)
    place_in_room(owner, apt, "bedroom", rng)
    iot = IoTNetwork.default()
    emo = MockEmotionDetector()
    emo.start()
    emo.inject("neutral")
    return Skills(apt, robot, owner, iot, emo)


@dataclass
class MCPServerBundle:
    """The compiled MCP server plus the world it's wired to, and the two
    plain async handler functions underneath (exposed for direct unit
    testing without going through the MCP protocol machinery)."""
    server: Any
    skills: Skills
    list_tools: Callable[[], Awaitable[list[Any]]]
    call_tool: Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


def build_server(skills: Skills | None = None) -> MCPServerBundle:
    try:
        from mcp.server.lowlevel import Server
        from mcp.types import Tool
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "mcp package not installed. Run `pip install mcp`."
        ) from exc

    skills = skills if skills is not None else build_world()
    server = Server("homemate")

    async def handle_list_tools() -> list[Tool]:
        return [
            Tool(name=t["name"], description=t.get("description", ""),
                 inputSchema=t["input_schema"])
            for t in TOOL_SCHEMAS
        ]

    async def handle_call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return dispatch_tool(skills, name, arguments or {})

    server.list_tools()(handle_list_tools)
    server.call_tool()(handle_call_tool)

    return MCPServerBundle(server=server, skills=skills,
                            list_tools=handle_list_tools, call_tool=handle_call_tool)


async def _run_stdio() -> None:
    from mcp.server.lowlevel import NotificationOptions
    from mcp.server.stdio import stdio_server

    bundle = build_server()
    async with stdio_server() as (read_stream, write_stream):
        await bundle.server.run(
            read_stream,
            write_stream,
            bundle.server.create_initialization_options(
                notification_options=NotificationOptions(tools_changed=False),
            ),
        )


def main() -> None:
    asyncio.run(_run_stdio())


if __name__ == "__main__":
    main()

"""MCP (Model Context Protocol) server for HomeMate.

Exposes the existing 17 robot tools (``homemate/cognition/tools.py::TOOL_SCHEMAS``)
over the standard MCP protocol so any MCP-compatible client — Claude Desktop,
Claude Code, or any other MCP client — can drive the simulated robot, not
just the in-process agents in ``homemate/cognition/``.

See ``server.py`` for the implementation and ``python -m homemate.mcp.server``
to run it.
"""

from __future__ import annotations

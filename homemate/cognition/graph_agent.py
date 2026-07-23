"""LangGraph-based dynamic ReAct agent.

Same tool surface, system prompt, dispatch path, and ``TurnResult`` contract
as :class:`~homemate.cognition.llm_agent.LLMAgent` — this is a drop-in
alternative *control-flow* implementation, not a different agent. Where
``LLMAgent._run_loop`` is a hand-written ``while tool_use: dispatch, ask
again`` loop, here the same decision (keep acting vs. stop; which tool(s) to
call next) is made by Claude inside an explicit LangGraph ``StateGraph``:

- ``agent`` node calls Claude with the current history + tools.
- A conditional edge inspects Claude's response and routes to ``tools``
  (there are pending tool calls) or ``END`` (Claude produced only text —
  the turn is done).
- ``tools`` dispatches every pending call via the shared ``dispatch_tool``
  path and loops back to ``agent``.

Claude decides which edge to take at every step; nothing here is
keyword-matched or scripted — contrast with the deterministic, stdlib-only
:class:`~homemate.planning.react.ReActPlanner` that ``MockLLM`` uses. That
planner stays untouched: it's the free/offline path the test suite and eval
baseline depend on. ``GraphAgent`` is an opt-in, API-key-requiring
alternative for demoing an explicit graph-based agent loop.

Requires the optional ``langgraph`` package (lazy-imported, per project
convention) plus a live ``ANTHROPIC_API_KEY``.
"""

from __future__ import annotations

import json
import os
from typing import Any, TypedDict

from ..action.skills import Skills
from ..config import LLM_MODEL
from ..memory import MemoryStore, build_episode_from_turn
from .llm_agent import SYSTEM_PROMPT, TurnResult
from .tools import TOOL_SCHEMAS, dispatch_tool


class _GraphState(TypedDict):
    history: list[dict[str, Any]]
    tool_trace: list[dict[str, Any]]
    spoken: list[str]
    final_text: str
    iterations: int
    pending_tool_uses: list[tuple[str, str, dict[str, Any]]]
    stop_reason: str | None


class GraphAgent:
    # Current turn's user message, used to drive semantic memory retrieval
    # in build_system().
    _current_query: str | None = None

    def __init__(self, skills: Skills, *, model: str, api_key: str,
                 max_iters: int = 12,
                 memory: MemoryStore | None = None) -> None:
        try:
            from anthropic import Anthropic
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "anthropic package not installed. Run `pip install -r requirements.txt`."
            ) from exc
        try:
            from langgraph.graph import END, StateGraph
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "langgraph package not installed. Run `pip install langgraph`."
            ) from exc
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY not set (see .env.example).")
        self.client = Anthropic(api_key=api_key)
        self.model = model
        self.skills = skills
        self.max_iters = max_iters
        self.memory = memory
        self.history: list[dict[str, Any]] = []
        self._graph = self._build_graph(StateGraph, END)

    # --- constructors ---

    @classmethod
    def from_env(cls, skills: Skills,
                 memory: MemoryStore | None = None) -> "GraphAgent":
        return cls(skills, model=LLM_MODEL,
                   api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
                   memory=memory)

    # --- prompt assembly (identical to LLMAgent) ---

    def _world_brief(self) -> str:
        s = self.skills
        return json.dumps({
            "robot_room": s.robot_room(),
            "owner_room_known_to_simulator_only": s.owner_room(),
            "owner_found_this_episode": s.owner_found,
            "devices": [{"id": d.device_id, "room": d.room, "kind": d.kind,
                         "state": d.state} for d in s.iot.list()],
        }, indent=2)

    def build_system(self) -> str:
        parts = [SYSTEM_PROMPT, "\n\nCurrent world snapshot:\n", self._world_brief()]
        if self.memory:
            brief = self.memory.memory_brief(self._current_query)
            if brief:
                parts.append("\n\nWhat you remember about this owner:\n")
                parts.append(brief)
        return "".join(parts)

    # --- graph nodes ---

    def _agent_node(self, state: _GraphState) -> dict[str, Any]:
        resp = self.client.messages.create(
            model=self.model,
            max_tokens=1024,
            system=self.build_system(),
            tools=TOOL_SCHEMAS,
            messages=state["history"],
        )
        assistant_blocks: list[dict[str, Any]] = []
        tool_uses: list[tuple[str, str, dict[str, Any]]] = []
        final_text = state["final_text"]

        for block in resp.content:
            if block.type == "text":
                if block.text.strip():
                    final_text = block.text.strip()
                assistant_blocks.append({"type": "text", "text": block.text})
            elif block.type == "tool_use":
                tool_uses.append((block.id, block.name, dict(block.input or {})))
                assistant_blocks.append({
                    "type": "tool_use",
                    "id": block.id,
                    "name": block.name,
                    "input": block.input,
                })

        return {
            "history": state["history"] + [{"role": "assistant", "content": assistant_blocks}],
            "final_text": final_text,
            "iterations": state["iterations"] + 1,
            "pending_tool_uses": tool_uses,
            "stop_reason": resp.stop_reason,
        }

    def _tools_node(self, state: _GraphState) -> dict[str, Any]:
        tool_trace = list(state["tool_trace"])
        spoken = list(state["spoken"])
        tool_results_block: list[dict[str, Any]] = []

        for tool_id, name, inp in state["pending_tool_uses"]:
            out = dispatch_tool(self.skills, name, inp)
            tool_trace.append({"name": name, "input": inp, "output": out})
            if name == "speak" and out.get("ok"):
                spoken.append(out["spoken"])
            tool_results_block.append({
                "type": "tool_result",
                "tool_use_id": tool_id,
                "content": json.dumps(out, ensure_ascii=False),
            })

        return {
            "history": state["history"] + [{"role": "user", "content": tool_results_block}],
            "tool_trace": tool_trace,
            "spoken": spoken,
            "pending_tool_uses": [],
        }

    def _route(self, state: _GraphState) -> str:
        """The conditional edge: Claude's own response decides where to go next."""
        if not state["pending_tool_uses"]:
            return "end"
        if state["stop_reason"] != "tool_use":
            return "end"
        if state["iterations"] >= self.max_iters:
            return "end"
        return "tools"

    def _build_graph(self, StateGraph: Any, END: Any) -> Any:
        graph = StateGraph(_GraphState)
        graph.add_node("agent", self._agent_node)
        graph.add_node("tools", self._tools_node)
        graph.set_entry_point("agent")
        graph.add_conditional_edges("agent", self._route, {"tools": "tools", "end": END})
        graph.add_edge("tools", "agent")
        return graph.compile()

    # --- run a turn ---

    def run_turn(self, user_message: str) -> TurnResult:
        room_start = self.skills.robot_room()
        self._current_query = user_message
        self.history.append({"role": "user", "content": user_message})

        init_state: _GraphState = {
            "history": self.history,
            "tool_trace": [],
            "spoken": [],
            "final_text": "",
            "iterations": 0,
            "pending_tool_uses": [],
            "stop_reason": None,
        }
        final_state = self._graph.invoke(
            init_state, config={"recursion_limit": self.max_iters * 2 + 4}
        )
        self.history = final_state["history"]

        result = TurnResult(
            spoken=final_state["spoken"],
            tool_trace=final_state["tool_trace"],
            final_text=final_state["final_text"],
        )
        self._record(user_message, room_start, result)
        return result

    def _record(self, user_message: str, room_start: str | None,
                result: TurnResult) -> None:
        if not self.memory:
            return
        ep = build_episode_from_turn(
            user_message=user_message,
            robot_room_start=room_start,
            robot_room_end=self.skills.robot_room(),
            owner_room=self.skills.owner_room() if self.skills.owner_found else None,
            tool_trace=result.tool_trace,
            spoken=result.spoken,
            final_text=result.final_text,
        )
        self.memory.record_episode(ep)

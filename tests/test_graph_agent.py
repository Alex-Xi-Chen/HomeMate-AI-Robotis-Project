"""Tests for the LangGraph-based dynamic agent (homemate/cognition/graph_agent.py).

No network, no real Anthropic API key: the graph-execution test scripts a
stub client so we can verify routing/dispatch/recording without hitting the
network. `langgraph` is an optional dependency (see requirements.txt) — if
it isn't installed, that test degrades to a no-op rather than failing, same
as the rest of this suite never touching the optional `anthropic`/`openai`
clients directly.
"""

from __future__ import annotations

import random
from pathlib import Path
from tempfile import TemporaryDirectory

from homemate.action.skills import Skills
from homemate.memory import Episode, MemoryStore
from homemate.perception.emotion import MockEmotionDetector
from homemate.world.apartment import Apartment
from homemate.world.entities import Owner, Robot, place_in_room
from homemate.world.iot import IoTNetwork


def _make_skills(seed: int = 1, emotion: str = "sad") -> Skills:
    rng = random.Random(seed)
    apt = Apartment()
    robot = Robot(0, 0)
    owner = Owner(0, 0)
    place_in_room(robot, apt, "living_room", rng)
    place_in_room(owner, apt, "bedroom", rng)
    iot = IoTNetwork.default()
    emo = MockEmotionDetector()
    emo.start()
    emo.inject(emotion)
    return Skills(apt, robot, owner, iot, emo)


def test_graph_agent_build_system_retrieves_by_current_query() -> None:
    """build_system() doesn't touch anthropic/langgraph, so this runs
    without either installed (bypass __init__ the same way the LLMAgent
    test does)."""
    from homemate.cognition.graph_agent import GraphAgent

    with TemporaryDirectory() as tmp:
        store = MemoryStore(Path(tmp))
        store.record_episode(Episode(
            timestamp="t0", user_message="brew coffee please", detected_emotion=None,
            robot_room_start=None, robot_room_end=None, owner_room=None,
        ))
        store.record_episode(Episode(
            timestamp="t1", user_message="open bedroom curtains", detected_emotion=None,
            robot_room_start=None, robot_room_end=None, owner_room=None,
        ))
        skills = _make_skills()

        agent = GraphAgent.__new__(GraphAgent)
        agent.skills = skills
        agent.memory = store
        agent.model = "claude-sonnet-4-6"
        agent.max_iters = 12
        agent.history = []
        agent._current_query = "can you make me some coffee"

        sys_text = agent.build_system()
        assert sys_text.index("brew coffee please") < sys_text.index("open bedroom curtains")


class _Block:
    def __init__(self, type_: str, **kw) -> None:
        self.type = type_
        for k, v in kw.items():
            setattr(self, k, v)


class _Resp:
    def __init__(self, content: list, stop_reason: str) -> None:
        self.content = content
        self.stop_reason = stop_reason


class _StubMessages:
    def __init__(self, responses: list) -> None:
        self._responses = iter(responses)

    def create(self, **kwargs) -> _Resp:
        return next(self._responses)


class _StubClient:
    def __init__(self, responses: list) -> None:
        self.messages = _StubMessages(responses)


def test_graph_agent_run_turn_dispatches_tools_via_graph_and_records_memory() -> None:
    """Scripts a two-turn Claude conversation (one tool call, then a final
    text-only reply) through a stub client and drives it through the real
    compiled LangGraph — verifies the conditional edge routes tools -> agent
    -> END correctly and that the episode gets recorded, all without a
    network call."""
    try:
        from langgraph.graph import END, StateGraph  # noqa: F401
    except ImportError:
        return  # optional dependency not installed — nothing to verify here

    from homemate.cognition.graph_agent import GraphAgent

    with TemporaryDirectory() as tmp:
        store = MemoryStore(Path(tmp))
        skills = _make_skills(emotion="tired")

        agent = GraphAgent.__new__(GraphAgent)
        agent.skills = skills
        agent.memory = store
        agent.model = "claude-sonnet-4-6"
        agent.max_iters = 12
        agent.history = []
        agent._current_query = None
        agent.client = _StubClient([
            _Resp(
                content=[_Block("tool_use", id="t1", name="find_owner", input={})],
                stop_reason="tool_use",
            ),
            _Resp(
                content=[_Block("text", text="Found the owner.")],
                stop_reason="end_turn",
            ),
        ])
        from langgraph.graph import END, StateGraph
        agent._graph = agent._build_graph(StateGraph, END)

        result = agent.run_turn("find my owner")

        assert any(t["name"] == "find_owner" for t in result.tool_trace)
        assert result.final_text == "Found the owner."
        assert store.profile().total_episodes == 1
        assert store.all_episodes()[0].user_message == "find my owner"

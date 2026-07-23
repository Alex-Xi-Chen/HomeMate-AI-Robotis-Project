"""Tests for LLMAgent's streaming path (homemate/cognition/llm_agent.py).

No network, no real Anthropic API key: scripts the exact event shapes the
Anthropic SDK's `messages.stream()` context manager yields (content block
start/text/input_json events, then `get_final_message()`) through a stub
client, same pattern as tests/test_graph_agent.py's stub for the non-
streaming API.
"""

from __future__ import annotations

import random

from homemate.action.skills import Skills
from homemate.cognition.llm_agent import LLMAgent
from homemate.perception.emotion import MockEmotionDetector
from homemate.world.apartment import Apartment
from homemate.world.entities import Owner, Robot, place_in_room
from homemate.world.iot import IoTNetwork


def _make_skills(seed: int = 1) -> Skills:
    rng = random.Random(seed)
    apt = Apartment()
    robot = Robot(0, 0)
    owner = Owner(0, 0)
    place_in_room(robot, apt, "living_room", rng)
    place_in_room(owner, apt, "bedroom", rng)
    iot = IoTNetwork.default()
    emo = MockEmotionDetector()
    emo.start()
    emo.inject("happy")
    return Skills(apt, robot, owner, iot, emo)


class _Event:
    def __init__(self, type_: str, **kw) -> None:
        self.type = type_
        for k, v in kw.items():
            setattr(self, k, v)


class _ContentBlock:
    def __init__(self, type_: str, **kw) -> None:
        self.type = type_
        for k, v in kw.items():
            setattr(self, k, v)


class _FinalMessage:
    def __init__(self, content: list, stop_reason: str) -> None:
        self.content = content
        self.stop_reason = stop_reason


class _FakeStream:
    def __init__(self, events: list, final_message: _FinalMessage) -> None:
        self._events = events
        self._final_message = final_message

    def __enter__(self) -> "_FakeStream":
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def __iter__(self):
        return iter(self._events)

    def get_final_message(self) -> _FinalMessage:
        return self._final_message


class _StubMessages:
    def __init__(self, streams: list[_FakeStream]) -> None:
        self._streams = iter(streams)

    def stream(self, **kwargs) -> _FakeStream:
        return next(self._streams)


class _StubClient:
    def __init__(self, streams: list[_FakeStream]) -> None:
        self.messages = _StubMessages(streams)


def _speak_stream() -> _FakeStream:
    events = [
        _Event("content_block_start",
               content_block=_ContentBlock("tool_use", name="speak")),
        _Event("input_json", snapshot={"text": "Hi"}),
        _Event("input_json", snapshot={"text": "Hi there!"}),
    ]
    final = _FinalMessage(
        content=[_ContentBlock("tool_use", id="t1", name="speak", input={"text": "Hi there!"})],
        stop_reason="tool_use",
    )
    return _FakeStream(events, final)


def _closing_text_stream() -> _FakeStream:
    events = [
        _Event("content_block_start", content_block=_ContentBlock("text")),
        _Event("text", snapshot="Done."),
    ]
    final = _FinalMessage(content=[_ContentBlock("text", text="Done.")], stop_reason="end_turn")
    return _FakeStream(events, final)


def test_run_loop_pushes_incremental_speak_text_then_a_new_utterance() -> None:
    deltas: list[tuple[int, str]] = []

    agent = LLMAgent.__new__(LLMAgent)
    agent.skills = _make_skills()
    agent.memory = None
    agent.model = "claude-sonnet-4-6"
    agent.max_iters = 12
    agent.history = []
    agent._current_query = None
    agent.on_stream = lambda idx, text: deltas.append((idx, text))
    agent.client = _StubClient([_speak_stream(), _closing_text_stream()])

    result = agent._run_loop()

    # Utterance 0 (the speak tool call) streamed in growing prefixes...
    assert deltas[0] == (0, "Hi")
    assert deltas[1] == (0, "Hi there!")
    # ...then utterance 1 (the closing text block) started fresh, not a
    # continuation of utterance 0.
    assert deltas[2] == (1, "Done.")

    assert result.spoken == ["Hi there!"]
    assert result.final_text == "Done."
    assert any(t["name"] == "speak" for t in result.tool_trace)


def test_run_loop_without_on_stream_still_works() -> None:
    agent = LLMAgent.__new__(LLMAgent)
    agent.skills = _make_skills()
    agent.memory = None
    agent.model = "claude-sonnet-4-6"
    agent.max_iters = 12
    agent.history = []
    agent._current_query = None
    agent.on_stream = None
    agent.client = _StubClient([_speak_stream(), _closing_text_stream()])

    result = agent._run_loop()

    assert result.spoken == ["Hi there!"]
    assert result.final_text == "Done."

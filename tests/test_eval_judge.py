"""Tests for the LLM-as-Judge layer (homemate/eval/judge.py) and its wiring
into EvalRunner/summarize/format_table.

No network, no real Anthropic API key: LLMJudge.judge() is exercised via a
stub client (same pattern as tests/test_graph_agent.py), and the
runner-level test injects a fake judge directly to avoid needing a live key
for the EvalRunner(judge=True) wiring path.
"""

from __future__ import annotations

from homemate.eval.criteria import tool_was_called
from homemate.eval.judge import JudgeVerdict, LLMJudge, _build_judge_prompt
from homemate.eval.runner import CriterionResult, EvalRunner, ScenarioResult, format_table, summarize
from homemate.eval.scenarios import Scenario


def _scenario() -> Scenario:
    return Scenario(
        id="s99_test", description="Test scenario", owner_room="bedroom",
        emotion="sad", message="please brew coffee",
        criteria=[tool_was_called("speak")],
    )


def _ctx() -> dict:
    return {
        "trace": [
            {"name": "find_owner", "input": {}, "output": {"ok": True}},
            {"name": "speak", "input": {"text": "Here you go."}, "output": {"ok": True, "spoken": "Here you go."}},
        ],
        "spoken": ["Here you go."],
        "final_text": "Done.",
    }


def test_build_judge_prompt_includes_scenario_context() -> None:
    scenario = _scenario()
    ctx = _ctx()
    rule_result = ScenarioResult(scenario_id=scenario.id, description=scenario.description,
                                  passed=1, total=1)
    prompt = _build_judge_prompt(scenario, ctx, rule_result)
    assert "please brew coffee" in prompt
    assert "sad" in prompt
    assert "find_owner" in prompt
    assert "Here you go." in prompt
    assert "1/1" in prompt


class _Block:
    def __init__(self, type_: str, **kw) -> None:
        self.type = type_
        for k, v in kw.items():
            setattr(self, k, v)


class _Resp:
    def __init__(self, content: list) -> None:
        self.content = content


class _StubMessages:
    def __init__(self, response: _Resp) -> None:
        self._response = response

    def create(self, **kwargs) -> _Resp:
        return self._response


class _StubClient:
    def __init__(self, response: _Resp) -> None:
        self.messages = _StubMessages(response)


def test_llm_judge_parses_submit_scores_tool_call() -> None:
    judge = LLMJudge.__new__(LLMJudge)
    judge.model = "claude-sonnet-4-6"
    judge.client = _StubClient(_Resp(content=[
        _Block("tool_use", name="submit_scores", input={
            "task_completion": 5, "empathy": 4, "naturalness": 3,
            "verdict": True, "reasoning": "Delivered coffee warmly.",
        }),
    ]))

    scenario = _scenario()
    result = judge.judge(scenario, _ctx(), ScenarioResult(
        scenario_id=scenario.id, description=scenario.description, passed=1, total=1))

    assert result.scenario_id == "s99_test"
    assert (result.task_completion, result.empathy, result.naturalness) == (5, 4, 3)
    assert result.verdict is True
    assert result.error is None
    assert result.overall == 4.0


def test_llm_judge_reports_error_when_model_skips_the_tool() -> None:
    judge = LLMJudge.__new__(LLMJudge)
    judge.model = "claude-sonnet-4-6"
    judge.client = _StubClient(_Resp(content=[_Block("text", text="I refuse.")]))

    scenario = _scenario()
    result = judge.judge(scenario, _ctx(), ScenarioResult(
        scenario_id=scenario.id, description=scenario.description, passed=1, total=1))

    assert result.error == "model did not call submit_scores"


class _FakeJudge:
    """Stands in for LLMJudge in EvalRunner wiring tests — avoids needing a
    live API key just to prove the plumbing works."""

    def __init__(self, verdict: JudgeVerdict) -> None:
        self._verdict = verdict
        self.calls = 0

    def judge(self, scenario, ctx, rule_result) -> JudgeVerdict:
        self.calls += 1
        return self._verdict


def test_eval_runner_attaches_judge_verdict_without_affecting_ok() -> None:
    runner = EvalRunner(judge=True)
    fake = _FakeJudge(JudgeVerdict(
        scenario_id="s99_test", task_completion=2, empathy=2, naturalness=2,
        verdict=False, reasoning="Mediocre.",
    ))
    runner._judge_client = fake

    scenario = _scenario()
    # Rule-based criteria still decide `ok` — a low judge score must not
    # flip a scenario that already satisfied its checklist.
    result = ScenarioResult(scenario_id=scenario.id, description=scenario.description,
                             passed=1, total=1,
                             criteria=[CriterionResult(name="tool_called:speak", ok=True)])
    result.judge = runner._judge_verdict(scenario, _ctx(), result)

    assert fake.calls == 1
    assert result.judge.verdict is False
    assert result.ok is True  # unaffected by the (failing) judge verdict


def test_summarize_and_format_table_surface_judge_averages() -> None:
    scenario = _scenario()
    r1 = ScenarioResult(scenario_id="s1", description="d1", passed=1, total=1,
                         criteria=[CriterionResult(name="c", ok=True)],
                         judge=JudgeVerdict(scenario_id="s1", task_completion=5, empathy=5,
                                            naturalness=5, verdict=True, reasoning=""))
    r2 = ScenarioResult(scenario_id="s2", description="d2", passed=1, total=1,
                         criteria=[CriterionResult(name="c", ok=True)],
                         judge=JudgeVerdict(scenario_id="s2", task_completion=3, empathy=3,
                                            naturalness=3, verdict=False, reasoning=""))

    s = summarize([r1, r2])
    assert s["judge"]["scored"] == 2
    assert s["judge"]["avg_task_completion"] == 4.0
    assert s["judge"]["verdict_pass_pct"] == 50.0

    table = format_table([r1, r2])
    assert "judge" in table.lower()
    assert "5.0/5" in table

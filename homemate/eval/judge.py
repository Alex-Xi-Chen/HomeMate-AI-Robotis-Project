"""LLM-as-Judge: an optional qualitative scoring layer on top of the
rule-based ``Criterion`` checks in ``criteria.py``.

The rule-based criteria (tool called, device state equals X, phrase spoken,
...) stay the ground truth for scenario pass/fail — they're free,
deterministic, and what the eval baseline / ablations report. They can't
see quality, though: whether the dialogue actually *read* as natural,
empathetic robot speech, or whether the overall turn would satisfy a human
owner beyond the letter of the checklist. ``LLMJudge`` adds that as a
second, independent, additive signal — never used to flip a criterion's
verdict.

This requires a live ``ANTHROPIC_API_KEY`` and is opt-in (``EvalRunner(judge=True)``
/ ``python -m homemate.eval --judge``); it is not part of the free MockLLM
baseline the test suite depends on.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

from .criteria import Ctx

if TYPE_CHECKING:
    from .runner import ScenarioResult
    from .scenarios import Scenario


JUDGE_SYSTEM_PROMPT = """You are an impartial evaluator of a home-companion
robot's single conversational turn. You will be shown the scenario, what
the owner said, the robot's tool calls, and everything the robot said back.
Score the turn honestly — a rule-based checklist has already verified the
mechanical facts (which tools ran, device state, keyword presence); your
job is the judgment calls the checklist can't make: did this actually feel
right for the owner?"""


SUBMIT_SCORES_TOOL: dict[str, Any] = {
    "name": "submit_scores",
    "description": "Submit your evaluation scores for this scenario.",
    "input_schema": {
        "type": "object",
        "properties": {
            "task_completion": {
                "type": "integer", "minimum": 1, "maximum": 5,
                "description": "Did the agent's actions + speech fulfil the "
                                "owner's request end-to-end?",
            },
            "empathy": {
                "type": "integer", "minimum": 1, "maximum": 5,
                "description": "Was the tone appropriate to the owner's "
                                "detected emotion (not just keyword-adjacent)?",
            },
            "naturalness": {
                "type": "integer", "minimum": 1, "maximum": 5,
                "description": "Did the dialogue read as natural, "
                                "non-robotic speech?",
            },
            "verdict": {
                "type": "boolean",
                "description": "Overall: would a human owner call this turn a success?",
            },
            "reasoning": {
                "type": "string",
                "description": "One or two sentences justifying the scores.",
            },
        },
        "required": ["task_completion", "empathy", "naturalness", "verdict", "reasoning"],
    },
}


@dataclass
class JudgeVerdict:
    scenario_id: str
    task_completion: int
    empathy: int
    naturalness: int
    verdict: bool
    reasoning: str
    error: str | None = None

    @property
    def overall(self) -> float:
        return round((self.task_completion + self.empathy + self.naturalness) / 3, 2)

    def to_json(self) -> dict[str, Any]:
        d = asdict(self)
        d["overall"] = self.overall
        return d


def _build_judge_prompt(scenario: "Scenario", ctx: Ctx, rule_result: "ScenarioResult") -> str:
    lines = [
        f"Scenario: {scenario.description}",
        f'Owner said: "{scenario.message}"',
        f"Owner's detected emotion (ground truth): {scenario.emotion}",
        "",
        f"Agent's tool calls ({len(ctx.get('trace', []))}):",
    ]
    for t in ctx.get("trace", []):
        ok = (t.get("output") or {}).get("ok")
        lines.append(f"  - {t.get('name')}({t.get('input', {})}) -> ok={ok}")
    lines.append("")
    lines.append("Agent's spoken lines:")
    for s in ctx.get("spoken", []):
        lines.append(f'  - "{s}"')
    lines.append("")
    lines.append(f"Final summary: {ctx.get('final_text', '')}")
    lines.append("")
    lines.append(f"(Rule-based checklist: {rule_result.passed}/{rule_result.total} criteria "
                  f"passed — for reference only; judge the turn on its own merits.)")
    return "\n".join(lines)


class LLMJudge:
    def __init__(self, *, model: str | None = None, api_key: str | None = None) -> None:
        try:
            from anthropic import Anthropic
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "anthropic package not installed. Run `pip install -r requirements.txt`."
            ) from exc
        from ..config import ANTHROPIC_API_KEY, LLM_MODEL
        key = api_key or ANTHROPIC_API_KEY
        if not key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY not set — LLM-as-Judge needs a live model "
                "(it scores dialogue quality, so there's no free/mock path)."
            )
        self.client = Anthropic(api_key=key)
        self.model = model or LLM_MODEL

    def judge(self, scenario: "Scenario", ctx: Ctx, rule_result: "ScenarioResult") -> JudgeVerdict:
        prompt = _build_judge_prompt(scenario, ctx, rule_result)
        resp = self.client.messages.create(
            model=self.model,
            max_tokens=512,
            system=JUDGE_SYSTEM_PROMPT,
            tools=[SUBMIT_SCORES_TOOL],
            tool_choice={"type": "tool", "name": "submit_scores"},
            messages=[{"role": "user", "content": prompt}],
        )
        for block in resp.content:
            if block.type == "tool_use" and block.name == "submit_scores":
                inp = block.input
                return JudgeVerdict(
                    scenario_id=scenario.id,
                    task_completion=int(inp["task_completion"]),
                    empathy=int(inp["empathy"]),
                    naturalness=int(inp["naturalness"]),
                    verdict=bool(inp["verdict"]),
                    reasoning=str(inp.get("reasoning", "")),
                )
        return JudgeVerdict(
            scenario_id=scenario.id, task_completion=0, empathy=0, naturalness=0,
            verdict=False, reasoning="",
            error="model did not call submit_scores",
        )

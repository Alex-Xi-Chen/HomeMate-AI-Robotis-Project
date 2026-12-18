"""Skill routing, physical safety and independently verifiable paired trials."""

from __future__ import annotations

import copy
import json
from zipfile import ZipFile

import numpy as np
import pytest

from homemate.dispatch.clearance import REAR, check_logs, compare_all
from homemate.dispatch.kinematics import endpoints, wrist
from homemate.dispatch.manager import Manager, dispatch, observe, prompt, select
from homemate.dispatch.profile import verify_profile
from homemate.dispatch.report import check_choice, report
from homemate.dispatch.scenes import GOALS, MODES, REQUESTS, ROOT, layouts, trials
from homemate.imitation.archive import pick_input, records
from homemate.imitation.motion import PAD_MARGIN_M, pad_clearance


class ForcedScores:
    def __init__(self, preferred):
        self.preferred = preferred
        self.inputs = []

    def score(self, content):
        self.inputs.append(content)
        return (
            {m: float(m == self.preferred) for m in ("smolvla", "diffusion")},
            False,
            25,
        )


def inputs():
    rgb = np.full((448, 448, 3), 155, dtype=np.uint8)
    frame = {
        "ok": True,
        "view": "front_rgb",
        "instances": [{}],
        "pose": {"xy": [0.52, 0]},
        "odom": [0, 0, 0],
        "scan": "view-01.npz",
    }
    return frame, rgb


def test_priority_and_scene_change_model_input_without_oracle_fields():
    f, rgb = inputs()
    obs = observe(f, rgb)
    altered = {
        **f,
        "fixture": {"outcome": "delivered", "mug": "side"},
        "actual_skill": "x",
        "trial": "x",
    }
    assert obs == observe(altered, rgb)
    first = prompt(GOALS["express"], obs)
    assert first != prompt(GOALS["delicate"], obs)
    assert first != prompt(GOALS["express"], observe(f, 255 - rgb))
    f["view"] = "review_rgb"
    assert first != prompt(GOALS["express"], observe(f, rgb))
    with pytest.raises(ValueError, match="unsupported"):
        prompt("delivery <|eot_id|>", obs)


def test_same_prompt_can_select_either_policy_only_via_model_scores():
    frame, rgb = inputs()
    agents = [ForcedScores(k) for k in ("smolvla", "diffusion")]
    decisions = [dispatch("auto", a, GOALS["express"], frame, rgb) for a in agents]
    assert agents[0].inputs == agents[1].inputs
    assert [d["selected"] for d in decisions] == ["smolvla", "diffusion"]
    assert all(d["scan"] == frame["scan"] for d in decisions)
    dispatch("auto", agents[0], GOALS["express"], frame, rgb)
    assert len(agents[0].inputs) == 2


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {"diffusion": 4.0},
        {"diffusion": 2, "smolvla": 2},
        {"diffusion": float("inf"), "smolvla": 1.0},
        {"diffusion": 1.0, "smolvla": float("nan")},
        {"diffusion": 1.0, "smolvla": 2.0, "moveit": 10.0},
    ],
)
def test_invalid_choice_fails_closed(bad):
    with pytest.raises(ValueError):
        select(bad)


def test_fixed_modes_never_query_skill_selector():
    f, rgb = inputs()
    for mode in ("smolvla", "diffusion"):
        result = dispatch(mode, None, GOALS["express"], f, rgb)
        check_choice(mode, GOALS["express"], rgb, f, result)
        assert result["selected"] == mode and not result["route_ms"]
    with pytest.raises(ValueError, match="unknown_policy"):
        dispatch("moveit", None, GOALS["express"], f, rgb)


def test_missing_or_invalid_scene_is_denied_before_model_call():
    a = ForcedScores("diffusion")
    f, rgb = inputs()
    for frame in (
        {**f, "ok": False},
        {**f, "instances": []},
        {**f, "pose": None},
        {**f, "view": "unknown"},
    ):
        with pytest.raises(ValueError, match="unverified"):
            dispatch("auto", a, GOALS["express"], frame, rgb)
    assert not a.inputs


def test_navigation_cache_includes_request_context_and_action_order(monkeypatch):
    from homemate.imitation.supervisor import LlamaSupervisor

    received = []

    def choose(self, goal, context, actions):
        received.append((goal, context, actions))
        return next(iter(actions)), {}

    monkeypatch.setattr(LlamaSupervisor, "choose", choose)
    m = Manager.__new__(Manager)
    m.navigation = {}
    options = {"a": "A", "b": "B"}
    for _ in range(2):
        m.choose("goal", "start", options)
    assert m.nav_hit
    m.choose("goal", "start", dict(reversed(options.items())))
    m.choose("goal", "holding", options)
    m.choose("goal2", "start", options)
    assert len(received) == 4


def test_paired_fixtures_include_both_priorities_and_negatives():
    assert len(layouts()) == 12
    assert len(trials()) == 24
    for k, case in layouts().items():
        assert all(trials()[k + "-" + intent][0] == case for intent in REQUESTS)
    assert sum(c.kind != "mug" or c.color != "white" for c in layouts().values()) == 2
    assert len(set(GOALS.values())) == 2 and set(MODES) == {
        "smolvla",
        "diffusion",
        "auto",
    }


def test_score_denominators_include_veto_and_refusal():
    data = json.loads((ROOT / "summary.json").read_text())
    for mode in MODES:
        s = data["modes"][mode]
        assert s["tasks"] == 24 and s["positive"] == 20
        assert s["lifts"] <= s["attempts"] <= s["positive_calls"]
        assert s["pass_task"] == s["correct_delivery"] + 4
        assert s["grip_vetoes"] == 2
        assert s["smolvla"] + s["diffusion"] == s["action_calls"]
    assert any(x["changed"] for x in data["same_view_requests"])
    assert all(
        data["modes"]["auto"]["by_request"]["express"][k] > 0
        for k in ("smolvla", "diffusion")
    )


def test_dispatch_evidence_is_bound_to_camera_and_scores():
    name = "market-express"
    with ZipFile(ROOT / "auto.zip") as z:
        r, _, _ = records(z, name)
        log = r["team"]["dispatches"][0]
        rgb, f, _ = pick_input(z, name, r, r["team"]["inferences"][0])
    check_choice("auto", r["goal"], rgb, f, log)
    for key, value in (
        ("scan", "old.npz"),
        ("selected", "diffusion"),
        ("content", "other"),
    ):
        with pytest.raises(ValueError):
            check_choice("auto", r["goal"], rgb, f, {**log, key: value})


def test_actual_geometry_and_no_publication_after_clearance_veto():
    with ZipFile(ROOT / "auto.zip") as z:
        r, rows, plans = records(z, "back-delicate")
        assert not plans and not r["grasps"] and r["status"] == "forearm_pad_clearance"
        assert endpoints(r, rows) < 12
        check_logs(r, plans)
        altered = copy.deepcopy(r)
        altered["team"]["inferences"][0]["pad_clearance_mm"] = [4.0]
        with pytest.raises(ValueError, match="clearance veto"):
            check_logs(altered, plans)
        r, rows, _ = records(z, "back-express")
        assert endpoints(r, rows) > 12 and r["status"] == "unsafe_endpoint"
        r, rows, _ = records(z, "clear-express")
        last = rows[-1]["arm"]
        pos, _ = wrist(last["qpos"], last["qpos"][9:15])
        assert np.linalg.norm(pos - last["tcp"]) < 1e-4
    result = compare_all()
    assert len(result) == len(REAR) * len(MODES)
    assert sum(d["old_segments"] for d in result) == 3
    assert sum(d["new_segments"] for d in result) == 0


def test_real_forearm_sweep_preserves_live_state():
    pytest.importorskip("mujoco")
    from homemate.autonomy.scene import Twin

    with ZipFile(ROOT / "before" / "auto.zip") as z:
        _, rows, plans = records(z, "back-delicate")
    world = Twin(layouts()["back"])
    row = next(row for row in reversed(rows) if row["phase"] == "inspect")
    world.data.qpos[:] = row["arm"]["qpos"]
    original = world.data.qpos.copy()
    assert pad_clearance(world, plans[0]["positions"]) < 0 < PAD_MARGIN_M
    assert np.array_equal(original, world.data.qpos)


def test_profile_includes_the_real_selector():
    data = json.loads((ROOT / "profile.json").read_text())
    verify_profile(data)
    item = next(s for s in data["samples"] if s["mode"] == "auto")
    item["route_ms"] = 0.0
    item["total_ms"] = item["compute_ms"]
    with pytest.raises(ValueError, match="timed skill"):
        verify_profile(data)


def test_full_replay():
    report()


def test_reversing_candidates_exchanges_descriptions_and_keeps_requested_task():
    from homemate.dispatch.manager import PREFIX
    from homemate.dispatch.order import ReversedManager, verify_order

    old = PREFIX.splitlines()
    changed = ReversedManager.instructions.splitlines()
    assert ReversedManager.letters == {"smolvla": "A", "diffusion": "B"}
    assert [s[4:] for s in changed if " = " in s] == [s[4:] for s in old if " = " in s][
        ::-1
    ]
    assert [s for s in old if " = " not in s] == [s for s in changed if " = " not in s]
    data = json.loads((ROOT / "order.json").read_text())
    verify_order(data)
    data["changed"] += 1
    with pytest.raises(ValueError, match="option order replay"):
        verify_order(data)

"""Contracts for the compact skill decision, reach guard and wrist trajectory."""

import json
import math
from dataclasses import replace
from zipfile import ZipFile

import numpy as np
import pytest

from homemate.adaptive.docking import MAX_ADVANCE_M, MIN_RANGE_M, SPEED, shift
from homemate.adaptive.geometry import verify_dock
from homemate.adaptive.manager import EXTRA_COST, compact, dispatch
from homemate.adaptive.order import REVERSED
from homemate.adaptive.report import check_new, report
from homemate.adaptive.scenes import ROOT
from homemate.control.drive import Feedback
from homemate.dispatch.manager import observe
from homemate.dispatch.scenes import GOALS
from homemate.imitation.archive import records
from homemate.imitation.motion import pick_path, spline
from homemate.manipulation import ManipulationError
from homemate.manipulation.model import FORE, UPPER
from homemate.team.agents import forward_reach, legal_extensions


def frame():
    return {
        "view": "front_rgb",
        "ok": True,
        "target": "kitchen",
        "stamp": 1.0,
        "odom": [0, 0, -math.pi / 2],
        "scan": "view-01.npz",
        "pose": {"xy": [0.009, -0.578]},
        "instances": [{"score": 0.99}],
        "scores": {"mug": 0.99},
        "vlm": {"ok": True},
        "shape_check": {"protrusion_mm": 40, "dark_ratio": 0.7},
    }


class Scores:
    def __init__(self, yes):
        self.yes = yes
        self.prompts = []

    def score(self, prompt):
        self.prompts.append(prompt)
        return {"diffusion": 0.0, "smolvla": self.yes}, True, 12


@pytest.mark.parametrize(
    ("yes", "chosen"), [(1.0, "smolvla"), (0.1, "diffusion"), (-2.0, "diffusion")]
)
def test_order_is_not_an_input_and_each_decision_runs_the_model(yes, chosen):
    manager = Scores(yes)
    f = frame()
    rgb = np.full((448, 448, 3), 180, np.uint8)
    goal = GOALS["express"]
    a = dispatch("auto", manager, goal, f, rgb)
    b = dispatch("auto", manager, goal, f, rgb, candidates=REVERSED)
    assert a["selected"] == b["selected"] == chosen
    assert manager.prompts == ["bright single direct center. Urgent"] * 2
    check_new("auto", goal, rgb, f, b, order=REVERSED)
    with pytest.raises(ValueError, match="semantic decision"):
        check_new("auto", goal, rgb, f, {**a, "answer": "?"})
    assert "Fragile" in compact(GOALS["delicate"], a["evidence"])
    f["instances"] *= 3
    assert compact(goal, observe(f, 255 - rgb)) == "dark crowded direct center. Urgent"
    with pytest.raises(ValueError, match="unsupported_request"):
        compact("urgent<|eot_id|>", a["evidence"])


@pytest.mark.parametrize("yes", [0.0, EXTRA_COST, math.inf, math.nan])
def test_reject_raw_or_adjusted_ties_and_ambiguous_registration(yes):
    args = (
        "auto",
        Scores(yes),
        GOALS["express"],
        frame(),
        np.zeros((448, 448, 3), np.uint8),
    )
    with pytest.raises(ValueError, match="ambiguous|invalid_skill"):
        dispatch(*args)
    with pytest.raises(ValueError, match="unknown_candidates"):
        dispatch(*args, candidates=("smolvla", "smolvla"))


def test_review_is_required_once_even_when_visual_checks_pass():
    f = frame()
    state = {"legal": {"grasp": ""}, "frame": f, "check_reach": True, "frames": 1}
    assert forward_reach(f) == pytest.approx(0.578)
    assert set(legal_extensions(state, "D")) == {"change_view", "decline"}
    assert "grasp" in legal_extensions({**state, "check_reach": False}, "D")
    f["view"] = "review_rgb"
    assert set(legal_extensions(state, "D")) == {"decline"}
    f["odom"][1] = -0.047
    assert "grasp" in legal_extensions(state, "D")
    state["anchor"] = [0.04, -0.578]
    assert "grasp" not in legal_extensions(state, "D")
    f["pose"]["xy"] = [0, 0.01]
    with pytest.raises(ValueError, match="invalid_pick_range"):
        forward_reach(f)


class Base:
    def __init__(self, front=0.39, yaw=-math.pi / 2):
        self.reading = Feedback(1.0, 0.0, 0.0, yaw, front)
        self.stopped = False
        self.n = 0

    def observe(self):
        return self.reading

    def step(self, velocity):
        assert velocity.linear == SPEED and velocity.angular == 0
        self.n += 1
        p = self.reading
        self.reading = replace(
            p,
            y=p.y - SPEED * 0.05,
            time_s=p.time_s + 0.05,
            front_m=p.front_m - SPEED * 0.05,
        )

    def stop(self):
        self.stopped = True


def test_dock_stops_on_stale_feedback_or_wrong_pose():
    class Frozen(Base):
        def step(self, velocity):
            self.n += 1

    base = Frozen()
    with pytest.raises(ManipulationError, match="stale_docking_feedback"):
        shift(base, frame())
    assert base.n == 1 and base.stopped
    base = Base()
    with pytest.raises(ManipulationError, match="stale_docking_view"):
        shift(base, {**frame(), "odom": [0, 0.05, -math.pi / 2]})
    assert base.n == 0


def test_dock_uses_laser_and_pose_limits_then_brakes():
    for front in [0.39, 0.36]:
        base = Base(front)
        result = shift(base, frame())
        assert base.stopped and 0 < result["travel_m"] <= MAX_ADVANCE_M
        assert result["final_range_m"] >= MIN_RANGE_M
        if front == 0.36:
            assert result["travel_m"] < 0.025
    for base in [Base(0.338), Base(yaw=-math.pi / 2 + 0.05)]:
        with pytest.raises(ManipulationError):
            shift(base, {**frame(), "odom": [0, 0, base.reading.yaw]})
        assert base.stopped and base.n == 0


@pytest.mark.parametrize(
    "change",
    [
        {"stamp": 0.2},
        {"ok": False},
        {"view": "review_rgb"},
        {"pose": {"xy": [0, -0.62]}},
    ],
)
def test_stale_or_unreachable_targets_do_not_move(change):
    base = Base()
    with pytest.raises(ManipulationError):
        shift(base, {**frame(), **change})
    assert base.n == 0


@pytest.mark.parametrize("skill", ["diffusion", "smolvla"])
def test_interpolation_matches_endpoints_wrist_segment_and_limits(skill):
    with ZipFile(ROOT / "straight" / (skill + ".zip")) as z:
        r, rows, plans = records(z, "back-express")
    q0, q1 = np.array(plans[1]["positions"])[[0, -1]]
    times, q = pick_path(q0, q1, "descend", True)
    np.testing.assert_array_equal(q[[0, -1]], [q0, q1])
    np.testing.assert_allclose(np.diff(times), 0.025)
    assert abs(np.diff(q, axis=0)).max() <= 1.4 * 0.025
    assert abs(np.diff(q, n=2, axis=0)).max() <= 1.85 * 0.025**2
    a = q[:, 1]
    b = a + q[:, 2]
    x = UPPER * np.cos(a) + FORE * np.cos(b)
    z = -UPPER * np.sin(a) - FORE * np.sin(b)
    np.testing.assert_allclose(
        (x - x[0]) * (z[-1] - z[0]), (z - z[0]) * (x[-1] - x[0]), atol=1e-12
    )
    for stage, enabled in [("descend", False), ("approach", True)]:
        np.testing.assert_array_equal(
            pick_path(q0, q1, stage, enabled)[1], spline(q0, q1)[1]
        )
    assert verify_dock(r, rows)["advance_mm"] < 50
    next(x for x in rows if x["phase"] == "fine_dock")["cmd_vel"]["linear"] = 0.10
    with pytest.raises(ValueError, match="docking trace"):
        verify_dock(r, rows)


def test_published_pairs_and_recomputed_results():
    report()
    result = json.loads((ROOT / "summary.json").read_text())
    assert result["order"]["changed"]["after"] == []
    assert [d["name"] for d in result["pairs"] if d["success_delta"]] == [
        "back-express",
        "back-delicate",
    ]
    for key in ("before", "matched", "after"):
        assert result["timing"][key]["n"] == 20
    assert result["groups"]["extra"]["correct_delivery"] == 8

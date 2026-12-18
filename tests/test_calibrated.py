"""Paired routing, cost calibration and end-to-end wall clock checks."""

import json
import math
from types import SimpleNamespace

import numpy as np
import pytest

from homemate.adaptive.manager import compact
from homemate.calibrated import ROOT
from homemate.calibrated.bank import BANK, grammar, margin, verify
from homemate.calibrated.fit import MODEL, calibration, fit, predict
from homemate.calibrated.parallel import BURST, METHODS, PROFILE, WORKERS, schedule
from homemate.calibrated.probe import PROBE, compare
from homemate.calibrated.report import report
from homemate.calibrated.router import Calibration, choose, dispatch, online
from homemate.calibrated.scenes import layouts, trials
from homemate.calibrated.timing import timeline
from homemate.calibrated.timing import verify as verify_waves
from homemate.dispatch.manager import LETTERS
from homemate.dispatch.scenes import GOALS
from homemate.dispatch.scenes import trials as old_trials


def test_complete_score_bank_and_invariance():
    cal = Calibration()
    assert set(cal.bank) == set(grammar()) and len(cal.bank) == 72
    for entry in cal.bank.values():
        expected = choose(entry, cal.cut, tuple(LETTERS))["selected"]
        for shift in (-1, 0, 1):
            shifted = {
                k: {"Yes": d["Yes"] + shift, "No": d["No"]} for k, d in entry.items()
            }
            assert margin(shifted) == pytest.approx(margin(entry))
            assert (
                choose(shifted, cal.cut, tuple(reversed(LETTERS)))["selected"]
                == expected
            )
    for ids in [("diffusion", "diffusion"), ("smolvla",), ("unknown", "diffusion")]:
        with pytest.raises(ValueError, match="unknown_candidates"):
            choose(entry, cal.cut, ids)


@pytest.mark.parametrize("damage", ["missing", "stale", "nan", "incomplete"])
def test_missing_or_invalid_precomputation(damage):
    data = json.loads(BANK.read_text())
    key = next(iter(grammar()))
    if damage == "missing":
        del data["rows"][key]
    elif damage == "stale":
        data["spec"]["prompts"]["quick"] = "other model prompt"
    elif damage == "nan":
        data["rows"][key]["care"]["Yes"] = math.nan
    else:
        del data["rows"][key]["care"]
    with pytest.raises(ValueError):
        verify(data)


def test_runtime_binds_measurements_and_refuses_unknown_content():
    cal = Calibration()
    manager = SimpleNamespace(calibration=cal, live=False)
    frame = {
        "ok": True,
        "pose": {"xy": [0.43, 0.03]},
        "view": "review_rgb",
        "odom": [0.0, 0.0, 0.0],
        "scan": "check",
        "instances": [{}, {}],
    }
    rgb = np.zeros((448, 448, 3), np.uint8)
    goal = GOALS["express"]
    d = dispatch("auto", manager, goal, frame, rgb)
    key = compact(goal, d["evidence"])
    assert key == "dark pair review offset. Urgent"
    assert d["logits"] == cal.bank[key] and d["source"] == "compiled"
    with pytest.raises(ValueError, match="unverified_view"):
        dispatch("auto", manager, goal, {**frame, "ok": False}, rgb)
    with pytest.raises(ValueError, match="unsupported_request"):
        dispatch("auto", manager, "other", frame, rgb)
    del cal.bank[key]
    with pytest.raises(ValueError, match="unregistered_prompt"):
        dispatch("auto", manager, goal, frame, rgb)


def test_failed_live_call_restores_shared_context():
    def fail(_):
        raise RuntimeError("model unavailable")

    net = SimpleNamespace(
        instructions="orig", prefix=b"old", _encode=str.encode, score=fail
    )
    with pytest.raises(RuntimeError):
        online(net, "dark pair review offset. Urgent")
    assert (net.instructions, net.prefix) == ("orig", b"old")


def test_cost_boundary_uses_only_historical_pairs_and_is_unit_invariant():
    d = calibration()
    assert d == json.loads(MODEL.read_text())
    assert len(d["rows"]) == 18 and len(d["folds"]) == 4
    assert {r["name"] for r in d["rows"]} <= set(old_trials())
    assert not set(old_trials()).intersection(trials())
    rows = [
        {**x, "delta": x["delta"] / (1000 if x["intent"] == "express" else 1)}
        for x in d["rows"]
    ]
    seconds = fit(rows)
    assert seconds["cut"] == d["model"]["cut"]
    assert seconds["weight_n_per_ms"] == pytest.approx(
        1000 * d["model"]["weight_n_per_ms"]
    )
    assert seconds["training"]["loss"] == pytest.approx(d["model"]["training"]["loss"])
    with pytest.raises(ValueError, match="no cost variation"):
        fit([{**r, "delta": 0} for r in rows])
    for x in (math.inf, math.nan, seconds["cut"]):
        with pytest.raises(ValueError, match="ambiguous"):
            predict(x, seconds["cut"])


def test_probe_uses_unseen_wording_and_does_not_fit_on_new_cases():
    result = compare(json.loads(PROBE.read_text()), Calibration())
    assert result["unique"] == 16
    assert {k: len(v) for k, v in result["changed"].items()} == {
        "before": 13,
        "fit_only": 11,
        "pair_only": 6,
        "after": 4,
    }
    assert all(k.endswith("-delicate") for k in result["changed"]["after"])


def test_matched_waves_have_equal_coverage():
    assert len(layouts()) == 18 and sum(c.aisle for c in layouts().values()) == 7
    for repeat in range(2):
        seen = []
        orders = set()
        for i, names, order in schedule():
            if i == repeat:
                assert len(names) == BURST == 2 * WORKERS and set(order) == set(METHODS)
                orders.add(order)
                seen.extend(names)
        assert sorted(seen) == sorted(trials()) and len(orders) == 6


@pytest.mark.parametrize("damage", ["clock", "worker", "action", "source"])
def test_benchmark_refuses_mismatched_results(damage):
    data = json.loads(PROFILE.read_text())
    w = data["waves"][0]
    sample = next(s for s in w["samples"] if s["choice"])
    if damage == "clock":
        sample["received_ns"] = sample["stamps_ns"][-1] - 1
    elif damage == "worker":
        sample["worker"] = (sample["worker"] + 1) % WORKERS
    elif damage == "action":
        sample["prediction"][0][0] += 0.5
    else:
        data["source"] = "different archive"
    with pytest.raises(ValueError):
        verify_waves(data)


def test_e2e_charges_queue_transfer_and_zero_action_rejections():
    data = json.loads(PROFILE.read_text())
    rows = list(timeline(data["waves"]))
    assert len(rows) == 216
    assert sum(not r["chosen"] for r in rows) == 36
    for r in rows:
        assert r["admission_ms"] > 0 and r["return_ms"] >= 0
        total = sum(
            r[k + "_ms"]
            for k in (
                "admission",
                "search",
                "perception",
                "dispatch",
                "action",
                "return",
            )
        )
        assert r["e2e_ms"] == pytest.approx(total)


def test_reproduce_entire_experiment():
    report()
    data = json.loads((ROOT / "summary.json").read_text())
    assert not data["changed_outcomes"]
    assert all(x["tasks"] == 36 and x["lifts"] == 30 for x in data["groups"].values())
    assert data["decision_audit"]["after_flips"] == 0

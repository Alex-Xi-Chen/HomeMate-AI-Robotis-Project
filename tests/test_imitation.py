"""Reproduce trial accounting, reject invalid trajectories and check policy boundaries."""

from __future__ import annotations

import json
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import pytest

from homemate.autonomy.arm import Arm
from homemate.imitation.archive import GROUPS, pick_input, records
from homemate.imitation.assets import ensure
from homemate.imitation.motion import Motion, spline, validated
from homemate.imitation.protocol import GOAL, PHASES, ROOT, chunk, designs, features
from homemate.imitation.report import checked_widths, report
from homemate.imitation.supervisor import LlamaSupervisor
from homemate.manipulation import ManipulationError
from homemate.manipulation.model import HOME


def example():
    with ZipFile(ROOT / "llama-smolvla.zip") as z:
        r, rows, plans = records(z, "kitchen")
        call = r["team"]["inferences"][0]
        rgb, frame, joints = pick_input(z, "kitchen", r, call)
    return r, rows, plans, rgb, frame, joints


def test_six_paired_archives_and_both_training_logs():
    report()
    summaries = json.loads((ROOT / "summary.json").read_text())
    assert tuple(summaries) == GROUPS
    assert sum(s["n"] for s in summaries.values()) == 72
    for row in summaries.values():
        assert row["positive"] == 10
        assert row["attempts"] >= row["lifts"] >= row["correct_delivery"]
        assert row["pass_task"] <= row["correct_delivery"] + 2


def test_only_training_layouts_fit_the_scaler():
    training = list(designs("train"))
    validation = list(designs("valid"))
    assert len(training) == 64 and len(validation) == 16
    assert training == list(designs("train"))
    assert not {x[2] for x in training}.intersection(x[2] for x in validation)
    assert {x[-1] for x in training} == {"front_rgb", "review_rgb"}


def test_policy_never_reads_fixture_or_ground_truth():
    _, _, plans, _, f, j = example()
    inputs = {k: f[k] for k in ("odom", "pose")}
    assert np.array_equal(features(f, j), features(inputs, j))
    assert features(inputs, j).shape == (12,)
    assert tuple(p["phase"] for p in plans[:4]) == PHASES
    with pytest.raises(ValueError, match="incomplete pick"):
        chunk(plans[1:4], 90)


def test_closed_vocabulary_prompt_rejects_control_tokens():
    assert "A. left\nB. right" in LlamaSupervisor.prompt(
        GOAL, "", {"a": "left", "b": "right"}
    )
    with pytest.raises(ValueError, match="control token"):
        LlamaSupervisor.prompt(GOAL, "<|eot_id|>", {"a": "left"})
    for actions in ({}, {str(i): "" for i in range(9)}):
        with pytest.raises(ValueError, match="option count"):
            LlamaSupervisor.prompt(GOAL, "", actions)


def test_missing_or_corrupt_weights_do_not_trigger_substitution(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="llama.gguf"):
        ensure("llama")
    from homemate.imitation.protocol import MODELS

    MODELS.mkdir(parents=True)
    (MODELS / "llama.gguf").write_bytes(b"bad checkpoint")
    with pytest.raises(ValueError, match="llama.gguf"):
        ensure("llama")


@pytest.mark.parametrize(
    "i,j,value,reason",
    [
        (0, 0, np.nan, "invalid_chunk"),
        (1, 0, 4.0, "joint_limits"),
        (3, 0, 0.1, "unsafe_stow"),
        (0, 6, 120, "inconsistent_width"),
        (2, 6, 90, "inconsistent_width"),
    ],
)
def test_unsafe_keyframes(i, j, value, reason):
    arr = np.column_stack([np.tile(HOME, (4, 1)), [126, 85, 85, 85]])
    arr[i, j] = value
    with pytest.raises(ManipulationError, match=reason):
        validated(arr, 85)


def test_reject_reordered_phase_before_transport():
    motion = Motion.__new__(Motion)
    motion.step = 0
    with pytest.raises(ManipulationError, match="out_of_order"):
        motion("lift")


def test_predicted_gap_does_reach_arm():
    seen = []

    def acquire(*args, **kwargs):
        seen.append((arm.gap_mm, kwargs["motion"]))

    hook = SimpleNamespace(gap=89.62)
    arm = SimpleNamespace(
        pick_motion=hook, gap_mm=84.0, acquire=acquire, metrics={"lift_m": 0.13}
    )
    Arm.try_pick(arm, (1.0, 1.0), "side_top", pose={"gap_mm": 89.6})
    assert seen == [(hook.gap, hook)]
    with pytest.raises(ManipulationError, match="unsupported_learned_bias"):
        Arm.try_pick(arm, (1.0, 1.0), "side_top", pose={"gap_mm": 89.6}, bias=0.072)


def test_verified_predictions_and_sil_feedback_cannot_be_replaced():
    r, rows, plans, _, frame, _ = example()
    [gap] = checked_widths(r, rows, plans, "smolvla")
    assert gap != frame["pose"]["gap_mm"] and gap == r["grasps"][0]["gap_mm"]
    plans[2]["positions"][5][0] += 0.004
    with pytest.raises(ValueError, match="trajectory substitution"):
        checked_widths(r, rows, plans, "smolvla")
    plans[2]["positions"][5][0] -= 0.004
    next(x for x in reversed(rows) if x["phase"] == "close")["h743"]["gap_mm"] = 84
    with pytest.raises(ValueError, match="jaw tracking"):
        checked_widths(r, rows, plans, "smolvla")


def test_velocity_and_acceleration_limits():
    for diff in (0.0, 0.01, 0.5, 1.0, 3.0, 6.1):
        q0 = np.zeros(6)
        t, q = spline(q0, q0 + diff)
        assert np.allclose(q[0], q0) and np.allclose(q[-1], q0 + diff)
        assert np.allclose(np.diff(t), 0.025)
        assert np.max(np.abs(np.diff(q, axis=0))) / 0.025 <= 1.4
        assert np.max(np.abs(np.diff(q, n=2, axis=0))) / 0.025**2 <= 1.85


def test_diffusion_checkpoint_is_deterministic_under_external_noise():
    torch = pytest.importorskip("torch")
    pytest.importorskip("safetensors")
    from homemate.imitation.learning import Picker

    _, _, _, rgb, frame, joints = example()
    model = Picker("diffusion")
    a = model.predict(rgb, frame, joints)
    torch.randn(5)
    b = model.predict(rgb, frame, joints)
    assert a.shape == (4, 7) and np.array_equal(a, b)
    assert not np.array_equal(model.predict(255 - rgb, frame, joints), a)


def test_speed_measurements_require_the_original_prompt_and_samples():
    from homemate.imitation.profile import verify_profile

    data = json.loads((ROOT / "profile.json").read_text())
    verify_profile(data)
    data["smolvla"]["samples_ms"].pop()
    with pytest.raises(ValueError, match="timing summary"):
        verify_profile(data)

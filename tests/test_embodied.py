"""Learned driving is optional. These tests never fetch weights or contact hardware."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from homemate.control.drive import MAX_LINEAR, TOLERANCE_M, Feedback, Velocity
from homemate.control.rosbridge import front_range
from homemate.embodied.fetch import DEFAULT_DIR, ensure_model
from homemate.embodied.policy import CHECKPOINT, WaypointPolicy

pytest.importorskip("PIL", reason="Install requirements-embodied.txt for camera tests")
from homemate.embodied.demo import SCENES, expected_outcome, run_episode
from homemate.embodied.vision import CupVerifier, decide, preprocess


def test_exported_actor_steers_in_both_directions() -> None:
    actor = WaypointPolicy()
    s = Feedback(1, 0, 0, 0, 5)
    assert actor(s, (1, 0)) == Velocity(MAX_LINEAR)
    assert actor(s, (0, 1)).angular < 0
    assert actor(s, (0, -1)).angular > 0
    assert actor(Feedback(2, 0, 0, math.pi / 2, 5), (0, -1)) == Velocity(MAX_LINEAR)


def test_corrupt_models_fail_closed(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Missing or corrupt"):
        ensure_model(tmp_path)
    with np.load(CHECKPOINT) as weights:
        bad = dict(weights)
    bad["w1"][0, 0] = np.nan
    np.savez(tmp_path / "bad.npz", **bad)
    with pytest.raises(ValueError, match="Invalid actor"):
        WaypointPolicy(tmp_path / "bad.npz")


def test_camera_and_score_checks() -> None:
    with pytest.raises(ValueError, match="RGB8"):
        preprocess(np.zeros((5, 5)))
    with pytest.raises(ValueError, match="No signal"):
        preprocess(np.zeros((4, 4, 3), dtype=np.uint8))
    with pytest.raises(ValueError, match="Invalid CLIP"):
        decide(np.array([np.nan, 1, 2]))
    assert decide(np.array([1.0, 0.9, 0.8]))["ok"] is False  # mug wins by too little
    assert decide(np.array([1005.0, 1000.0, 1000.0]))["ok"] is True


def test_ros_scan_includes_float32_boundary_beams() -> None:
    scan = {
        "range_min": 0.01,
        "range_max": 10.0,
        "angle_min": float(np.float32(-math.pi / 6)),
        "angle_increment": float(np.float32(math.pi / 6)),
        "ranges": [0.23, 3.0, 0.27],
    }
    assert front_range(scan) == 0.23


def test_ppo_blocked_before_device(tmp_path: Path) -> None:
    pytest.importorskip("mujoco")
    result = run_episode(
        "blocked", tmp_path, lambda _: pytest.fail("unexpected camera"), WaypointPolicy()
    )
    assert expected_outcome(result)
    assert not result["ok"] and result["inspection"] is None
    last = result["last_drive"]["last"]
    assert 0.17 < last["front_m"] <= 0.30
    assert not (tmp_path / "camera.png").exists()


@pytest.fixture(scope="module")
def clip() -> CupVerifier:
    pytest.importorskip("mujoco")
    pytest.importorskip("onnxruntime")
    pytest.importorskip("tokenizers")
    if not (DEFAULT_DIR / "model_quantized.onnx").exists():
        pytest.skip("Run python -m homemate.embodied.fetch for CLIP integration tests")
    return CupVerifier()


@pytest.mark.parametrize("scene", SCENES[:-1])
def test_rgb_changes_the_task(scene: str, tmp_path: Path, clip: CupVerifier) -> None:
    from PIL import Image

    result = run_episode(scene, tmp_path, clip, WaypointPolicy())
    assert expected_outcome(result)
    assert result["ok"] == (scene == "mug")
    assert result["events"][0]["output"]["drive"]["error_m"] <= TOLERANCE_M
    assert result["inspection"] == clip(np.array(Image.open(tmp_path / "camera.png")))
    rows = [json.loads(row) for row in (tmp_path / "trace.jsonl").read_text().splitlines()]
    assert rows[-1]["cmd_vel"] == {"linear": 0, "angular": 0}
    if scene == "mug":
        assert result["events"][-1]["output"]["delivered"] == ["coffee"]
    else:
        assert rows[-1]["phase"] == "inspect_cup"


def test_negative_vision_decision_vetoes_a_real_mug(tmp_path: Path, clip: CupVerifier) -> None:
    def reject(rgb):
        assert clip(rgb)["label"] == "mug"
        return decide(np.array([0.1, 0.0, 0.0]))

    result = run_episode("mug", tmp_path, reject, WaypointPolicy())
    assert result["status"] == "visual_rejection" and result["inventory"] == []
    assert result["events"][-1]["tool"] == "inspect_cup"
    assert not expected_outcome(result)


def test_native_ros2_roundtrip(tmp_path: Path, monkeypatch, clip: CupVerifier) -> None:
    pytest.importorskip("rclpy")
    monkeypatch.setenv("ROS_AUTOMATIC_DISCOVERY_RANGE", "OFF")
    result = run_episode("mug", tmp_path, clip, WaypointPolicy(), ros2=True)
    assert expected_outcome(result)
    counts = result["ros2_messages"]
    assert counts["cmd_vel"] > 100
    assert counts["odom"] == counts["scan"] == counts["cmd_vel"] + 1
    assert counts["camera/image_raw"] == 1


def test_training_environment_and_export(tmp_path: Path) -> None:
    pytest.importorskip("mujoco")
    pytest.importorskip("stable_baselines3")
    from gymnasium.utils.env_checker import check_env

    from homemate.embodied.train import PPO, WaypointEnv, export

    env = WaypointEnv()
    check_env(env, skip_render_check=True)
    model = PPO("MlpPolicy", env, policy_kwargs={"net_arch": [32, 32]}, seed=2, device="cpu")
    export(model, tmp_path / "actor.npz")

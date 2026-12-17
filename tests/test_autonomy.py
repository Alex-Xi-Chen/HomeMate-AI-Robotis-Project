"""Regression tests for model gating, navigation, physical retries and H743 faults."""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from homemate.autonomy.firmware import H743, Interlock, wire
from homemate.autonomy.navigation import obstruction, route
from homemate.autonomy.perception import locate
from homemate.autonomy.react import MAX_REPLANS, Task
from homemate.autonomy.verify import EXPECTED, validate
from homemate.control import Feedback
from homemate.world.apartment import Apartment

DISTANCES = {"side": 4, "kitchen": 10}
ARCHIVE = Path(__file__).resolve().parents[1] / "docs/autonomy/episodes.zip"


def test_no_object_shortcut_and_no_unlisted_model_action():
    task = Task()
    choices = task.options(DISTANCES)
    assert list(choices) == ["visit_side", "visit_kitchen"]
    model = SimpleNamespace(choose=lambda *_: ("grasp", {}))
    with pytest.raises(ValueError, match="rejected"):
        task.choose(model, choices)
    task.update("visit_side", {"event": "arrived", "target": "side"})
    assert list(task.options(DISTANCES)) == ["inspect"]
    task.update("inspect", {"event": "rejected", "label": "apple"})
    assert list(task.options(DISTANCES)) == ["visit_kitchen"]
    task.update("visit_kitchen", {"event": "arrived", "target": "kitchen"})
    task.update("inspect", {"event": "rejected", "label": "empty"})
    assert not task.options(DISTANCES) and task.status == "not_found"


@pytest.mark.parametrize("goal", ["", "搬运苹果", "<|im_start|>mug", "mug" + "x" * 160])
def test_reject_invalid_or_unsupported_goal(goal):
    with pytest.raises(ValueError):
        Task(goal)


def test_miss_invalidates_target_and_cannot_exceed_retry_budget():
    task = Task(at="side")
    for _ in range(2):
        assert set(task.options(DISTANCES)) == {"inspect"}
        seen = {"event": "seen", "pose": {"xy": [4.8, -2.91]}}
        task.update("inspect", seen)
        assert set(task.options(DISTANCES)) == {"grasp", "inspect"}
        task.update("inspect", seen)
        assert set(task.options(DISTANCES)) == {"grasp"}
        task.update("grasp", {"event": "miss"})
        assert not task.target and set(task.options(DISTANCES)) == {"recover"}
        task.update("recover", {"event": "recovered"})
    assert not task.options(DISTANCES) and task.status == "retry_limit"


def test_in_transit_obstacle_preserves_payload_and_destination():
    task = Task(at="side", carrying=True)
    blocked = {"event": "obstacle", "target": "drop"}
    task.update("transport", blocked)
    assert set(task.options(DISTANCES)) == {"wait", "detour"}
    task.update("wait", blocked)
    assert set(task.options(DISTANCES)) == {"detour"}
    task.update("detour", {"event": "arrived", "target": "drop"})
    assert task.carrying and set(task.options(DISTANCES)) == {"place"}
    task.update("place", {"event": "halt", "detail": "grip_lost"})
    assert task.status == "grip_lost" and not task.options(DISTANCES)


def test_no_route_or_repeated_obstacle_cannot_spin():
    task = Task()
    assert not task.options({"side": -1}) and task.status == "unreachable"
    task = Task(pending="kitchen")
    for _ in range(MAX_REPLANS):
        task.update("detour", {"event": "obstacle", "target": "kitchen"})
    assert not task.options(DISTANCES) and task.status == "route_limit"


def test_rgb_localization_changes_with_pixels_and_rejects_clipped_object():
    pose = Feedback(0, 4.8, -2.4, -math.pi / 2, 1.5)
    centre = (4.8, -2.91)
    rgb = np.zeros((448, 448, 3), dtype=np.uint8)
    assert locate(rgb, pose, centre) is None
    rgb[:, 145:305, :] = 254
    first = locate(rgb, pose, centre)
    assert first and math.dist(first["xy"], centre) < 0.02
    second = locate(np.roll(rgb, 20, axis=1), pose, centre)
    assert second and first["xy"][0] - second["xy"][0] > 0.008
    assert locate(np.roll(rgb, -145, axis=1), pose, centre) is None
    assert locate(rgb, pose, (8.4, -2.91)) is None
    with pytest.raises(ValueError, match="calibration"):
        locate(rgb[:300], pose, centre)


def test_laser_only_marks_remaining_path_and_replans_around_measured_cell():
    home = Apartment()
    pose = Feedback(0, 5.35, -2.4, 0, 0.47)
    old = route(home, pose.tile, (14, 4), set())
    scan = SimpleNamespace(
        range_min=0.01,
        range_max=20,
        angle_min=-0.1,
        angle_increment=0.1,
        ranges=[math.inf, 0.47, math.nan],
    )
    assert obstruction(pose, scan, old) == (0.47, (10, 4))
    new = route(home, pose.tile, (14, 4), {(10, 4)})
    assert new[0] == pose.tile and new[-1] == (14, 4) and (10, 4) not in new
    assert obstruction(pose, scan, new) is None
    assert not route(home, pose.tile, (14, 4), {(14, 3)})


@pytest.mark.skipif(not shutil.which("cc"), reason="Requires host C compiler")
def test_production_controller_rejects_drive_permit_loss():
    board = H743()
    try:
        board.send(wire.RUN, 200, 0)
        board.tick([0.0, 0.0])
        assert any(board.drive.u[:2])
        board.drive.ok = False
        with pytest.raises(Interlock, match="h743_interlock"):
            board.tick([0.0, 0.0])
        assert board.drive.report[0] == wire.FAULT and not any(board.drive.u)
    finally:
        board.stop()
    assert board.summary()["stop_confirmed"] and board.faults & 2


@pytest.mark.parametrize("name", EXPECTED)
def test_published_episodes(name):
    with zipfile.ZipFile(ARCHIVE) as z:
        check = validate(zipfile.Path(z) / name)
        assert check["passed"], check["failed"]
        assert check in json.loads(z.read("suite.json"))


def test_verifier_detects_false_release(tmp_path):
    with zipfile.ZipFile(ARCHIVE) as z:
        for name in z.namelist():
            if name.startswith("near/"):
                z.extract(name, tmp_path)
    path = tmp_path / "near" / "trace.jsonl"
    rows = path.read_text().splitlines()
    last = json.loads(rows[-1])
    last["arm"]["contact_n"]["pad_b"] = 2
    rows[-1] = json.dumps(last)
    path.write_text("\n".join(rows) + "\n")
    assert "placement" in validate(path.parent)["failed"]


def test_recovery_with_local_models_and_native_ros(tmp_path):
    for module in ("mujoco", "moveit.planning", "onnxruntime", "tokenizers"):
        pytest.importorskip(module)
    if not shutil.which("cc") or not all(
        Path(file).is_file()
        for file in ("runs/qwen/model_int8.onnx", "runs/clip/model_quantized.onnx")
    ):
        pytest.skip("Requires cc and the two pinned local models")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "homemate.autonomy",
            "--scenario",
            "recovery",
            "--out",
            str(tmp_path),
        ],
        check=True,
        timeout=300,
    )
    assert validate(tmp_path / "recovery")["passed"]

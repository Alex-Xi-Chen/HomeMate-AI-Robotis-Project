"""Physical invariants, failure cases and a real native MoveIt/ROS 2 run."""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import numpy as np
import pytest

from homemate.control import Velocity
from homemate.manipulation import ManipulationError
from homemate.manipulation.model import HOME, NAMES, SRDF, urdf, vertical_seed
from homemate.manipulation.scene import DEST, KITCHEN, OPEN, PADS, build_sim
from homemate.manipulation.servo import contacts, require_grip, verified_placement
from homemate.manipulation.trajectory import decode, interpolate
from homemate.world.apartment import Apartment


def test_kinematic_chain_and_unreachable_target():
    robot = ET.fromstring(urdf())
    assert [e.get("name") for e in robot.findall("joint[@type='revolute']")] == NAMES
    assert len(set(NAMES)) == 6
    assert ET.fromstring(SRDF).find("group/chain").get("tip_link") == "grasp"
    with pytest.raises(ValueError, match="workspace"):
        vertical_seed(1.5, 0, 0.5, 0)


@pytest.fixture
def sim():
    pytest.importorskip("mujoco")
    return build_sim(Apartment(), "mug")


def test_cup_is_free_and_initial_contact_does_not_count_as_success(sim):
    import mujoco

    assert sim.model.joint("cup_free").type[0] == mujoco.mjtJoint.mjJNT_FREE
    assert sim.model.body_gravcomp[sim.model.body("cup").id] == 0
    assert sim.model.neq == 0 and sim.model.nu == 10
    assert contacts(sim)["kitchen_top"] > 1
    with pytest.raises(ManipulationError, match="grip_lost"):
        require_grip(sim, contacts(sim))
    with pytest.raises(ManipulationError, match="unstable_placement"):
        verified_placement(sim)
    control = sim.data.ctrl[2:].copy()
    sim.step(Velocity(0.2))
    sim.stop()
    np.testing.assert_array_equal(sim.data.ctrl[2:], control)


def test_trajectory_rejects_named_and_timing_errors(sim):
    def msg(name, seconds, pos):
        def point(t, p):
            stamp = SimpleNamespace(sec=t, nanosec=0)
            return SimpleNamespace(time_from_start=stamp, positions=p)

        return SimpleNamespace(joint_names=name, points=[point(0, HOME), point(seconds, pos)])

    for bad in (msg(NAMES, 0, HOME), msg(NAMES, 1, [math.nan] * 6), msg(NAMES[::-1], 1, HOME)):
        with pytest.raises(ManipulationError):
            decode(bad)
    with pytest.raises(ManipulationError, match="outside_limits"):
        interpolate(sim, msg(NAMES, 1, [4.0] * 6))
    steps = interpolate(sim, msg(NAMES, 1, HOME))
    assert steps.shape[1:] == (25, 8)
    assert np.allclose(steps[:, :, -2:], OPEN)
    sim.setpoints = steps[0]
    with pytest.raises(ValueError, match="stationary"):
        sim.step(Velocity(0.2))


@pytest.fixture(scope="module")
def planner(tmp_path_factory):
    pytest.importorskip("mujoco")
    pytest.importorskip("moveit.planning")
    from homemate.manipulation.planner import Planner

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("ROS_AUTOMATIC_DISCOVERY_RANGE", "OFF")
        patch.setenv("ROS_LOG_DIR", str(tmp_path_factory.mktemp("ros")))
        if not os.getenv("AMENT_PREFIX_PATH"):
            patch.setenv("AMENT_PREFIX_PATH", sys.prefix)
        instance = Planner()
        try:
            yield instance
        finally:
            instance.close()


def test_moveit_forward_kinematics_matches_mujoco(planner, sim):
    q = [sim.data.joint(name).qpos[0] for name in NAMES]
    p = planner.state(q).get_pose("grasp").position
    base = sim.data.body("base")
    measured = base.xmat.reshape(3, 3).T @ (sim.data.site("grasp").xpos - base.xpos)
    np.testing.assert_allclose(measured, [p.x, p.y, p.z], atol=2e-5)


def test_moveit_rejects_colliding_goal(planner):
    from geometry_msgs.msg import Pose
    from moveit_msgs.msg import CollisionObject
    from shape_msgs.msg import SolidPrimitive

    box = SolidPrimitive(type=SolidPrimitive.BOX, dimensions=[0.08, 0.08, 0.08])
    pose = Pose()
    pose.position.x, pose.position.z = 0.48, 0.38
    pose.orientation.w = 1.0
    obstacle = CollisionObject(
        id="test_wall", operation=CollisionObject.ADD, primitives=[box], primitive_poses=[pose]
    )
    obstacle.header.frame_id = "base"
    obstacle.pose.orientation.w = 1.0
    monitor = planner.node.get_planning_scene_monitor()
    with monitor.read_write() as scene:
        scene.apply_collision_object(obstacle)
    try:
        target = planner.solve(0.48, 0.0, 0.38, np.eye(3))
        with pytest.raises(ManipulationError, match="arm_collision"):
            planner.plan(HOME, target)
    finally:
        with monitor.read_write() as scene:
            obstacle.operation = CollisionObject.REMOVE
            scene.apply_collision_object(obstacle)


@pytest.fixture(scope="module")
def verifier():
    pytest.importorskip("onnxruntime")
    pytest.importorskip("tokenizers")
    if not Path("runs/clip/model_quantized.onnx").is_file():
        pytest.skip("Run python -m homemate.embodied.fetch to test the full camera pipeline")
    from homemate.embodied.vision import CupVerifier

    return CupVerifier()


def _episode(planner, verifier, directory):
    from homemate.embodied.demo import run_episode
    from homemate.embodied.policy import WaypointPolicy

    return run_episode("mug", directory, verifier, WaypointPolicy(), planner=planner)


def test_moveit_physical_delivery(planner, verifier, tmp_path):
    result = _episode(planner, verifier, tmp_path)
    metrics = result["manipulation"]
    assert result["ok"] and result["status"] == "delivered" and metrics["placed"]
    assert metrics["plans"] == 9 and metrics["carry_samples"] > 300
    assert metrics["lift_m"] > 0.1 and metrics["max_tilt_deg"] < 10
    assert result["ros2_messages"]["arm/joint_trajectory"] == 11
    assert result["ros2_messages"]["joint_states"] >= 18
    plans = json.loads((tmp_path / "plans.json").read_text())
    assert plans["joints"] == NAMES
    for segment in plans["segments"]:
        assert np.all(np.diff(segment["times"]) > 0) and segment["final_error_rad"] < 0.015
    rows = [json.loads(row) for row in (tmp_path / "trace.jsonl").read_text().splitlines()]
    np.testing.assert_allclose(rows[0]["arm"]["cup"][:2], KITCHEN, atol=0.002)
    for row in rows:
        if row["phase"] == "deliver_item":
            forces = row["arm"]["contact_n"]
            assert min(forces[n] for n in PADS) > 1
            assert not {"kitchen_top", "delivery_top"}.intersection(forces)
    for row in rows[-10:]:
        assert row["phase"] == "settle"
        assert set(row["arm"]["contact_n"]) == {"delivery_top"}
        assert math.dist(row["arm"]["cup"][:2], DEST) < 0.025
    xyz = np.asarray([row["arm"]["cup"] for row in rows])
    assert np.linalg.norm(np.diff(xyz, axis=0), axis=1).max() < 0.04


@pytest.mark.parametrize("fault", ["open", "drop"])
def test_no_delivery_if_grip_fails(planner, verifier, tmp_path, monkeypatch, fault):
    from homemate.manipulation import servo

    if fault == "open":
        monkeypatch.setattr(servo, "CLOSED", OPEN)
    else:
        pickup = servo.Servo.pickup

        def release_after_lifting(self):
            pickup(self)
            self.sim.data.ctrl[-2:] = OPEN

        monkeypatch.setattr(servo.Servo, "pickup", release_after_lifting)
    result = _episode(planner, verifier, tmp_path)
    assert not result["ok"] and result["status"] == "grip_lost"
    assert result["inventory"] == [] and not result["manipulation"]["placed"]
    assert not any("delivered" in event["output"] for event in result["events"])

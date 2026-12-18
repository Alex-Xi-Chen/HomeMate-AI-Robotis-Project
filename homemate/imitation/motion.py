"""Bound and check learned joint keyframes before issuing trajectory commands."""

from __future__ import annotations

import math
import time

import numpy as np

from ..manipulation import ManipulationError
from ..manipulation.model import HOME, JOINTS, NAMES
from ..manipulation.servo import CLEARANCE_Z
from .protocol import PHASES

PAD_MARGIN_M = 0.001


def pad_clearance(sim, positions):
    """Measure the capsule-to-pad gap on a copy of the parked MuJoCo world."""
    import mujoco as mj

    model = sim.model
    shadow = mj.MjData(model)
    shadow.qpos[:] = sim.data.qpos
    shadow.mocap_pos[:] = sim.data.mocap_pos
    link = model.body("forearm").id
    capsules = [
        i
        for i in range(model.ngeom)
        if model.geom_bodyid[i] == link
        and model.geom_type[i] == mj.mjtGeom.mjGEOM_CAPSULE
    ]
    if len(capsules) != 1:
        raise ManipulationError("unknown_forearm_geometry")
    pads = [model.geom(n).id for n in ("pad_a", "pad_b")]
    indices = [model.joint(n).qposadr[0] for n in NAMES]
    minimum = 0.20
    for q in positions:
        shadow.qpos[indices] = q
        mj.mj_fwdPosition(model, shadow)
        for pad in pads:
            distance = mj.mj_geomDistance(model, shadow, capsules[0], pad, 0.20, None)
            if not math.isfinite(distance):
                raise ManipulationError("invalid_clearance")
            minimum = min(minimum, distance)
    return minimum


def validated(prediction, measured_gap):
    a = np.asarray(prediction, dtype=float)
    if a.shape != (4, 7) or not np.isfinite(a).all():
        raise ManipulationError("invalid_chunk")
    for i, joint in enumerate(JOINTS):
        if (a[:, i] < joint[4]).any() or (a[:, i] > joint[5]).any():
            raise ManipulationError("joint_limits")
    if np.max(abs(a[-1, :6] - HOME)) > 0.04:
        raise ManipulationError("unsafe_stow")
    if abs(a[0, 6] - 126) > 0.5 or np.max(abs(a[1:, 6] - measured_gap)) > 1.5:
        raise ManipulationError("inconsistent_width")
    return a[:, :6], float(np.clip(a[1:, 6].mean(), 84, 100))


def spline(q0, q1):
    """Quintic rest-to-rest segment bounded in velocity and acceleration."""
    distance = float(np.max(abs(q1 - q0)))
    duration = max(0.5, 1.875 * distance / 1.4, math.sqrt(5.78 * distance / 1.85))
    steps = math.ceil(duration / 0.025)
    u = np.linspace(0.0, 1.0, steps + 1)[:, None]
    positions = q0 + (q1 - q0) * u**3 * (10 - 15 * u + 6 * u**2)
    return np.arange(steps + 1) * 0.025, positions


def message(times, positions):
    from builtin_interfaces.msg import Duration
    from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint

    msg = JointTrajectory(joint_names=NAMES)
    for t, q in zip(times, positions, strict=True):
        seconds, nanos = divmod(round(t * 1e9), 10**9)
        msg.points.append(
            JointTrajectoryPoint(
                positions=q.tolist(),
                time_from_start=Duration(sec=seconds, nanosec=nanos),
            )
        )
    return msg


class Motion:
    """Learned pick only. The planning scene may veto, but never replace, a trajectory."""

    def __init__(self, arm, frame, prediction, log):
        import mujoco as mj

        self.arm = arm
        self.log = log
        start = time.perf_counter()
        self.q, self.gap = validated(prediction, frame["pose"]["gap_mm"])
        self.step = 0
        shadow = mj.MjData(arm.sim.model)
        shadow.qpos[:] = arm.sim.data.qpos
        p = frame["pose"]
        errors = []
        for i in range(3):
            for name, value in zip(NAMES, self.q[i], strict=True):
                shadow.joint(name).qpos[0] = value
            mj.mj_forward(arm.sim.model, shadow)
            target = (*p["xy"], p["xyz"][2] if i == 1 else CLEARANCE_Z)
            errors.append(math.dist(target, shadow.site("grasp").xpos))
            if errors[-1] > 0.012 or shadow.site("grasp").xmat[8] < math.cos(
                math.radians(6)
            ):
                raise ManipulationError("unsafe_endpoint")
        log.update(
            gap_mm=self.gap,
            endpoint_error_m=errors,
            guard_ms=(time.perf_counter() - start) * 1000,
        )

    def __call__(self, phase):
        if self.step >= len(PHASES) or phase != PHASES[self.step]:
            raise ManipulationError("out_of_order")
        arm = self.arm
        arm.phase(phase)
        q0 = arm.topics.read()[:6]
        start = time.perf_counter()
        times, positions = spline(q0, self.q[self.step])
        distance = pad_clearance(arm.sim, positions)
        self.log.setdefault("pad_clearance_mm", []).append(distance * 1000)
        if distance < PAD_MARGIN_M:
            self.log["guard_ms"] += (time.perf_counter() - start) * 1000
            raise ManipulationError("forearm_pad_clearance")
        arm.planner.update_scene(arm.sim)
        with arm.planner.node.get_planning_scene_monitor().read_only() as scene:
            if any(
                scene.is_state_colliding(arm.planner.state(q), "arm", False)
                for q in positions
            ):
                raise ManipulationError("arm_collision")
        self.log["guard_ms"] += (time.perf_counter() - start) * 1000
        self.step += 1
        arm.plans.append(
            {
                "phase": phase,
                "times": times.tolist(),
                "positions": positions.tolist(),
                "source": "learned",
            }
        )
        arm.play(message(times, positions))
        error = float(max(abs(arm.topics.read()[:6] - positions[-1])))
        arm.plans[-1]["final_error_rad"] = error
        if error > 0.015:
            raise ManipulationError("joint_tracking_error")

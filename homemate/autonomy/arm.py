"""Only an unloaded, stationary miss may be recovered automatically."""

from __future__ import annotations

from ..control import Velocity
from ..manipulation import ManipulationError
from ..manipulation.model import HOME
from ..manipulation.scene import CUP_H, PADS, TABLE_Z
from ..manipulation.servo import CLEARANCE_Z, Servo, contacts, tilt
from .firmware import JawTopics


class Arm(Servo):
    def __init__(self, physics, base, planner, sample, phase):
        super().__init__(physics, base, planner, sample, phase)
        self.jaw = JawTopics(physics, base)
        self.last_width = self.jaw.feedback()
        self.missed_at = None
        self.gap_mm = 84.0
        self.pick_yaw = 0.0
        self.pick_motion = None

    def grip(self, close):
        self.phase("close" if close else "release")
        goal = self.gap_mm if close else 126
        self.jaw.set_gap(goal)
        steady = 0
        for _ in range(260):
            self.base.step(Velocity())
            self.last_width = self.jaw.feedback()
            steady = steady + 1 if abs(self.last_width - goal) < 0.15 else 0
            if steady >= 6:
                return
        raise ManipulationError("gripper_timeout")

    def try_pick(self, xy, support, *, bias=0.0, pose=None):
        pose = pose or {}
        self.gap_mm = pose.get("gap_mm", 84.0)
        if self.pick_motion is not None:
            self.gap_mm = self.pick_motion.gap
        self.pick_yaw = pose.get("yaw_rad") or 0.0
        height = pose["xyz"][2] if "xyz" in pose else TABLE_Z + CUP_H
        if not (
            84 <= self.gap_mm <= 100
            and abs(self.pick_yaw) <= 0.72
            and 0.425 <= height <= 0.445
            and pose.get("tilt_deg", 0) <= 5
        ):
            raise ManipulationError("unsafe_grasp_geometry")
        # A benchmark can perturb the commanded TCP. The outcome always
        # comes from the physical contacts, never from the perturbation flag.
        commanded = (xy[0] + bias, xy[1])
        try:
            if self.pick_motion is None:
                self.acquire(commanded, support, yaw=self.pick_yaw, height=height)
            else:
                if bias:
                    raise ManipulationError("unsupported_learned_bias")
                self.acquire(
                    commanded, support, yaw=self.pick_yaw, height=height,
                    motion=self.pick_motion,
                )
        except ManipulationError as exc:
            if str(exc) != "grip_lost" or self.holding or not self.has_object:
                raise
            forces = contacts(self.sim)
            if (
                forces.get(support, 0) < 1
                or any(forces.get(p, 0) > 0.05 for p in PADS)
                or tilt(self.sim.data.body("cup")) > 4
            ):
                raise
            self.missed_at = commanded
            return {"event": "miss", "commanded_xy": commanded, "forces_n": forces}
        return {
            "event": "lifted",
            "commanded_xy": commanded,
            "lift_m": self.metrics["lift_m"],
        }

    def clear_miss(self):
        if self.missed_at is None or self.holding:
            raise ManipulationError("unsafe_recovery")
        self.grip(False)
        self.move("retreat", self.aim(self.missed_at, CLEARANCE_Z, yaw=self.pick_yaw))
        self.move("retract", self.planner.state(HOME))
        self.missed_at = None

"""Only an unloaded, stationary miss may be recovered automatically."""

from __future__ import annotations

from ..control import Velocity
from ..manipulation import ManipulationError
from ..manipulation.model import HOME
from ..manipulation.scene import PADS
from ..manipulation.servo import CLEARANCE_Z, Servo, contacts, tilt
from .firmware import JawTopics


class Arm(Servo):
    def __init__(self, physics, base, planner, sample, phase):
        super().__init__(physics, base, planner, sample, phase)
        self.jaw = JawTopics(physics, base)
        self.last_width = self.jaw.feedback()
        self.missed_at = None

    def grip(self, close):
        self.phase("close" if close else "release")
        goal = 84 if close else 126
        self.jaw.set_gap(goal)
        steady = 0
        for _ in range(260):
            self.base.step(Velocity())
            self.last_width = self.jaw.feedback()
            steady = steady + 1 if abs(self.last_width - goal) < 0.15 else 0
            if steady >= 6:
                return
        raise ManipulationError("gripper_timeout")

    def try_pick(self, xy, support, *, bias=0.0):
        # A benchmark can perturb the commanded TCP. The outcome always
        # comes from the physical contacts, never from the perturbation flag.
        commanded = (xy[0] + bias, xy[1])
        try:
            self.acquire(commanded, support)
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
        self.move("retreat", self.aim(self.missed_at, CLEARANCE_Z))
        self.move("retract", self.planner.state(HOME))
        self.missed_at = None

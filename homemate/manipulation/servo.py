"""Close the grasp and placement loops using contact forces and measured poses."""

from __future__ import annotations

import math

import numpy as np

from ..control import Velocity
from . import ManipulationError
from .model import HOME, NAMES
from .scene import CLOSED, CUP_H, DEST, KITCHEN, OPEN, PADS, TABLE_Z
from .trajectory import ArmTopics, decode

CLEARANCE_Z = 0.575


def contacts(sim):
    """Summed normal force in newtons per body in contact with the cup."""
    import mujoco

    found = {}
    cup = sim.model.body("cup").id
    for i, contact in enumerate(sim.data.contact):
        a, b = sim.model.geom_bodyid[contact.geom]
        if cup not in (a, b):
            continue
        other = sim.model.body(b if a == cup else a).name
        wrench = np.zeros(6)
        mujoco.mj_contactForce(sim.model, sim.data, i, wrench)
        found[other] = found.get(other, 0.0) + float(wrench[0])
    return found


def tilt(cup):
    return math.degrees(math.acos(float(np.clip(cup.xmat[8], -1.0, 1.0))))


def require_grip(sim, forces):
    cup = sim.data.body("cup")
    offset = np.linalg.norm(cup.xpos - sim.data.site("grasp").xpos)
    if min(forces.get(n, 0.0) for n in PADS) < 1.0 or tilt(cup) > 10.0 or offset > 0.02:
        raise ManipulationError("grip_lost")


def verified_placement(sim):
    cup = sim.data.body("cup")
    forces = contacts(sim)
    error = math.dist(DEST, cup.xpos[:2])
    speed = np.linalg.norm(sim.data.joint("cup_free").qvel[:3])
    if (
        error > 0.025
        or abs(cup.xpos[2] - TABLE_Z - CUP_H) > 0.003
        or tilt(cup) > 4.0
        or speed > 0.01
        or forces.get("delivery_top", 0) < 1.0
        or any(n in forces for n in PADS)
    ):
        raise ManipulationError("unstable_placement")
    return {
        "error_m": error,
        "tilt_deg": tilt(cup),
        "speed_m_s": float(speed),
        "support_n": forces["delivery_top"],
        "position": cup.xpos.tolist(),
    }


class Servo:
    def __init__(self, physics, base, planner, sample, phase):
        self.sim = physics.sim
        self.base = base
        self.planner = planner
        self.sample = sample
        self.phase = phase
        self.topics = ArmTopics(physics, base)
        self.plans = []
        self.holding = False
        self.metrics = {"carry_samples": 0, "placed": False}
        self.has_object = "cup" in {self.sim.model.body(i).name for i in range(self.sim.model.nbody)}

    def telemetry(self):
        data = self.sim.data
        out = {"qpos": data.qpos.tolist(), "tcp": data.site("grasp").xpos.tolist()}
        if self.has_object:
            cup = data.body("cup")
            forces = contacts(self.sim)
            out.update(cup=cup.xpos.tolist(), tilt_deg=tilt(cup), contact_n=forces)
        return out

    def monitor(self, phase, reading):
        if not self.holding:
            return
        forces = reading["contact_n"]
        try:
            require_grip(self.sim, forces)
        except ManipulationError:
            self.holding = False
            raise
        if phase == "deliver_item":
            self.metrics["carry_samples"] += 1
            self.metrics["min_pad_force_n"] = min(
                self.metrics.get("min_pad_force_n", math.inf), *(forces[n] for n in PADS)
            )
            self.metrics["max_tilt_deg"] = max(
                self.metrics.get("max_tilt_deg", 0.0), reading["tilt_deg"]
            )
            if reading["cup"][2] - CUP_H < TABLE_Z + 0.08:
                raise ManipulationError("insufficient_carry_clearance")

    def play(self, msg):
        for block in self.topics.send(msg):
            self.sim.setpoints = block
            state = self.base.step(Velocity())
            self.sample(state, Velocity())

    def move(self, name, goal):
        self.phase(name)
        self.planner.update_scene(self.sim)
        measured = self.topics.read()[:6]
        msg = self.planner.plan(measured, goal)
        times, positions = decode(msg)
        if list(msg.joint_names) != NAMES or max(abs(positions[0] - measured)) > 0.01:
            raise ManipulationError("unexpected_plan_start")
        self.plans.append({"phase": name, "times": times.tolist(), "positions": positions.tolist()})
        self.play(msg)
        error = float(max(abs(self.topics.read()[:6] - positions[-1])))
        self.plans[-1]["final_error_rad"] = error
        if error > 0.015:
            raise ManipulationError("joint_tracking_error")

    def grip(self, close):
        from builtin_interfaces.msg import Duration
        from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint

        self.phase("close" if close else "release")
        start = JointTrajectoryPoint(positions=self.topics.read()[-2:].tolist())
        end = JointTrajectoryPoint(
            positions=[CLOSED if close else OPEN] * 2, time_from_start=Duration(nanosec=450000000)
        )
        self.play(JointTrajectory(joint_names=list(PADS), points=[start, end]))

    def aim(self, xy, height, *, yaw=0.0):
        base = self.sim.data.body("base")
        inv = base.xmat.reshape(3, 3).T
        x, y, z = inv @ (np.array([*xy, height]) - base.xpos)
        # At zero yaw the handle points along -X. Rotate the closing axis with it.
        level = np.array([[0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
        if yaw:
            c, s = math.cos(yaw), math.sin(yaw)
            level = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]) @ level
        return self.planner.solve(x, y, z, inv @ level)

    def pickup(self):
        self.acquire(KITCHEN, "kitchen_top")

    def acquire(self, target, support, *, yaw=0.0, height=TABLE_Z + CUP_H, motion=None):
        """Plan from the current parked pose to the selected worktop."""
        if not self.has_object:
            raise ManipulationError("empty_grasp")
        if motion is None:
            def planned_motion(phase):
                if phase == "stow":
                    self.move(phase, self.planner.state(HOME))
                else:
                    z = height if phase == "descend" else CLEARANCE_Z
                    self.move(phase, self.aim(target, z, yaw=yaw))

            motion = planned_motion
        motion("approach")
        motion("descend")
        self.grip(True)
        require_grip(self.sim, contacts(self.sim))
        self.holding = True
        motion("lift")
        lift = float(self.sim.data.body("cup").xpos[2] - CUP_H - TABLE_Z)
        if lift < 0.1 or support in contacts(self.sim):
            raise ManipulationError("lift_failed")
        self.metrics["lift_m"] = lift
        motion("stow")

    def place(self):
        if not self.holding or self.metrics["carry_samples"] == 0:
            raise ManipulationError("no_carried_cup")
        pan = self.aim(DEST, CLEARANCE_Z).joint_positions["pan"]
        self.move("turn_to_table", self.planner.state([pan, *HOME[1:]]))
        self.move("extend", self.aim(DEST, CLEARANCE_Z))
        self.move("lower", self.aim(DEST, TABLE_Z + CUP_H + 0.003))
        self.holding = False
        self.grip(False)
        verified_placement(self.sim)
        self.move("withdraw", self.aim(DEST, CLEARANCE_Z))
        self.move("home", self.planner.state(HOME))
        self.phase("settle")
        for _ in range(10):
            self.sample(self.base.step(Velocity()), Velocity())
            self.metrics["placement"] = verified_placement(self.sim)
        self.metrics["placed"] = True

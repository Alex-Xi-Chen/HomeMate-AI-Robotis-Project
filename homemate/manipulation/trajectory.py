"""MoveIt joint trajectory validation, interpolation and private ROS 2 transport."""

from __future__ import annotations

import math

import numpy as np

from . import ManipulationError
from .model import NAMES
from .scene import PADS

ACTUATORS = NAMES + list(PADS)


def decode(msg):
    names = list(msg.joint_names)
    times = np.array([p.time_from_start.sec + 1e-9 * p.time_from_start.nanosec for p in msg.points])
    goals = np.asarray([p.positions for p in msg.points], dtype=float)
    if (
        names not in (NAMES, list(PADS))
        or len(times) < 2
        or times[0] != 0
        or times[-1] > 15
        or not np.all(np.diff(times) > 0)
        or goals.shape != (len(times), len(names))
        or not np.isfinite(goals).all()
    ):
        raise ManipulationError("invalid_trajectory")
    return times, goals


def interpolate(sim, msg):
    """Retain the other actuators' targets, including gripper pressure during transport."""
    times, goals = decode(msg)
    columns = [ACTUATORS.index(n) for n in msg.joint_names]
    limits = sim.model.actuator_ctrlrange[2:][columns]
    if np.any(goals < limits[:, 0]) or np.any(goals > limits[:, 1]):
        raise ManipulationError("trajectory_outside_limits")
    dt = sim.model.opt.timestep
    steps = round(0.05 / dt)
    if steps < 1 or not math.isclose(steps * dt, 0.05):
        raise ManipulationError("incompatible_physics_tick")
    count = math.ceil((times[-1] + 0.35) / (dt * steps))
    t = dt * np.arange(1, steps * count + 1)
    controls = np.tile(sim.data.ctrl[2:], (len(t), 1))
    for col, values in zip(columns, goals.T, strict=True):
        controls[:, col] = np.interp(t, times, values)
    return controls.reshape(-1, steps, len(ACTUATORS))


class ArmTopics:
    """Deliver the timed path to the simulator node and return measured joint states."""

    def __init__(self, physics, base):
        from sensor_msgs.msg import JointState
        from trajectory_msgs.msg import JointTrajectory

        self.physics = physics
        self.base = base
        self.path = None
        self.state = None
        self.command = base.node.create_publisher(JointTrajectory, "arm/joint_trajectory", 1)
        self.feedback = physics.node.create_publisher(JointState, "joint_states", 1)
        physics.node.create_subscription(JointTrajectory, "arm/joint_trajectory", self.receive, 1)
        base.node.create_subscription(JointState, "joint_states", self.measure, 1)
        base.counts.update({"arm/joint_trajectory": 0, "joint_states": 0})
        base.wait(
            lambda: self.command.get_subscription_count() and self.feedback.get_subscription_count(), 5.0
        )

    def receive(self, msg):
        self.base.counts["arm/joint_trajectory"] += 1
        self.path = interpolate(self.physics.sim, msg)

    def measure(self, msg):
        self.base.counts["joint_states"] += 1
        self.state = msg

    def read(self):
        from rclpy.time import Time
        from sensor_msgs.msg import JointState

        data = self.physics.sim.data
        msg = JointState(name=ACTUATORS, position=[float(data.joint(n).qpos[0]) for n in ACTUATORS])
        msg.header.stamp = Time(seconds=data.time).to_msg()
        self.state = None
        self.feedback.publish(msg)
        self.base.wait(lambda: self.state is not None)
        if self.state.header.stamp != msg.header.stamp or self.state.name != ACTUATORS:
            raise ManipulationError("invalid_joint_feedback")
        return np.asarray(self.state.position)

    def send(self, msg):
        self.path = None
        self.command.publish(msg)
        self.base.wait(lambda: self.path is not None)
        return self.path

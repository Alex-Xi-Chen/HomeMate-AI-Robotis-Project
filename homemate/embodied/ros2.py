"""Lockstep ROS 2 transport between a local MuJoCo node and a controller node.

The controller only sees ROS messages. The simulator advances one 50 ms control
tick per received Twist, so rendering or CPU inference cannot accumulate commands.
"""

from __future__ import annotations

import math
import time
import uuid
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager

import numpy as np
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.context import Context
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.time import Time
from sensor_msgs.msg import Image, LaserScan

from ..control.drive import Feedback, Velocity
from ..control.mujoco_base import RAYS, MujocoBase
from ..control.rosbridge import front_range
from .station import capture


def _stamp(msg) -> float:
    stamp = msg.header.stamp
    return stamp.sec + stamp.nanosec * 1e-9


class PhysicsNode:
    """Simulator side. The sensor messages all carry simulation time."""

    def __init__(self, node: Node, sim: MujocoBase):
        self.node = node
        self.sim = sim
        self.odom = node.create_publisher(Odometry, "odom", 1)
        self.scan = node.create_publisher(LaserScan, "scan", 1)
        self.camera = node.create_publisher(Image, "camera/image_raw", 1)
        node.create_subscription(Twist, "cmd_vel", self._command, 1)

    def _command(self, msg: Twist) -> None:
        self.sim.step(Velocity(msg.linear.x, msg.angular.z))
        self.publish_state()

    def publish_state(self) -> None:
        state = self.sim.observe()
        stamp = Time(seconds=state.time_s).to_msg()
        odom = Odometry()
        odom.header.stamp, odom.header.frame_id = stamp, "odom"
        odom.child_frame_id = "base_link"
        pose = odom.pose.pose
        pose.position.x, pose.position.y = state.x, state.y
        pose.orientation.z = math.sin(state.yaw / 2)
        pose.orientation.w = math.cos(state.yaw / 2)
        vx, vy = self.sim.data.qvel[:2]
        odom.twist.twist.linear.x = float(vx * math.cos(state.yaw) + vy * math.sin(state.yaw))
        odom.twist.twist.angular.z = float(self.sim.data.qvel[5])
        self.odom.publish(odom)

        scan = LaserScan()
        scan.header.stamp, scan.header.frame_id = stamp, "base_link"
        scan.angle_min, scan.angle_max = math.radians(RAYS[0]), math.radians(RAYS[-1])
        scan.angle_increment = math.radians(RAYS.step)
        scan.range_min, scan.range_max, scan.scan_time = 0.01, 20.0, 0.05
        scan.ranges = [float(d) if d >= 0 else math.inf for d in self.sim.data.sensordata]
        self.scan.publish(scan)

    def publish_image(self) -> None:
        pixels = capture(self.sim)
        msg = Image()
        msg.header.stamp = Time(seconds=self.sim.data.time).to_msg()
        msg.header.frame_id = "front_rgb_optical"
        msg.height, msg.width = pixels.shape[:2]
        msg.encoding, msg.step = "rgb8", msg.width * 3
        msg.data = pixels.tobytes()
        self.camera.publish(msg)


class Ros2Base:
    """Controller side of the private, synchronous simulation connection."""

    def __init__(self, node: Node, executor: SingleThreadedExecutor):
        self.node = node
        self.executor = executor
        self.cmd = node.create_publisher(Twist, "cmd_vel", 1)
        self.on_step = None
        self.messages = {}
        self.counts = {"cmd_vel": 0, "odom": 0, "scan": 0, "camera/image_raw": 0}
        for kind, topic in ((Odometry, "odom"), (LaserScan, "scan"), (Image, "camera/image_raw")):

            def receive(msg, name=topic):
                self.messages[name] = msg
                self.counts[name] += 1

            node.create_subscription(kind, topic, receive, 1)

    def wait(self, condition, timeout: float = 2.0) -> None:
        deadline = time.monotonic() + timeout
        while not condition():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("ROS 2 simulation discovery or sensor timeout")
            self.executor.spin_once(timeout_sec=min(0.05, remaining))

    def observe(self) -> Feedback:
        self.wait(lambda: "odom" in self.messages and "scan" in self.messages)
        odom, scan = self.messages["odom"], self.messages["scan"]
        if odom.header.stamp != scan.header.stamp:
            raise ValueError("Unsynchronized ROS 2 simulation feedback")
        pose = odom.pose.pose
        fields = ("range_min", "range_max", "angle_min", "angle_increment", "ranges")
        front = front_range({key: getattr(scan, key) for key in fields})
        yaw = 2 * math.atan2(pose.orientation.z, pose.orientation.w)
        return Feedback(_stamp(odom), pose.position.x, pose.position.y, yaw, front)

    def step(self, command: Velocity) -> Feedback:
        self.messages.clear()
        msg = Twist()
        msg.linear.x, msg.angular.z = float(command.linear), float(command.angular)
        self.cmd.publish(msg)
        self.counts["cmd_vel"] += 1
        state = self.observe()
        if self.on_step is not None:
            self.on_step(state, command)
        return state

    def stop(self) -> None:
        # Same settling time as MujocoBase.stop().
        for _ in range(4):
            self.step(Velocity())

    def image(self) -> np.ndarray:
        self.wait(lambda: "camera/image_raw" in self.messages)
        msg = self.messages.pop("camera/image_raw")
        if msg.header.stamp != self.messages["odom"].header.stamp or msg.encoding != "rgb8":
            raise ValueError("Expected a synchronized RGB8 image")
        return np.frombuffer(msg.data, dtype=np.uint8).reshape(msg.height, msg.width, 3)


@contextmanager
def ros2_simulation(sim: MujocoBase) -> Iterator[tuple[Ros2Base, PhysicsNode]]:
    """No global /cmd_vel, remapping arguments or hardware connections."""
    with ExitStack() as stack:
        ctx = Context()
        # Episode logs live under --out. Avoid process-wide ROS logging to ~/.ros.
        ctx.init(args=[], initialize_logging=False)
        stack.callback(ctx.shutdown)
        namespace = f"/homemate_sim_{uuid.uuid4().hex}"
        executor = SingleThreadedExecutor(context=ctx)

        def add_node(name):
            node = Node(name, context=ctx, namespace=namespace, use_global_arguments=False)
            stack.callback(node.destroy_node)
            executor.add_node(node)
            return node

        physics = PhysicsNode(add_node("mujoco"), sim)
        base = Ros2Base(add_node("controller"), executor)
        stack.callback(executor.shutdown)
        stack.callback(sim.stop)
        pubs = (physics.odom, physics.scan, physics.camera, base.cmd)
        base.wait(lambda: all(pub.get_subscription_count() for pub in pubs), timeout=5.0)
        physics.publish_state()
        base.observe()
        yield base, physics

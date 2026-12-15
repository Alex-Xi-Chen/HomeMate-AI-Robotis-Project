"""ROS 2 over rosbridge. A connection only subscribes unless explicitly armed."""

from __future__ import annotations

import json
import math
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from .drive import MAX_SAMPLE_GAP_S, STOP_M, Feedback, Velocity


def front_range(scan: dict[str, Any]) -> float:
    """Minimum valid return within 30 degrees of the base's forward axis."""
    lower, upper = scan["range_min"], scan["range_max"]
    start, delta = scan["angle_min"], scan["angle_increment"]
    if not all(map(math.isfinite, (start, delta, lower, upper))) or not delta or not (0 <= lower < upper):
        raise ValueError("Invalid LaserScan geometry")
    distances = []
    for i, value in enumerate(scan["ranges"]):
        angle = math.remainder(start + i * delta, math.tau)
        # LaserScan angles are float32. Retain both boundary rays after rounding.
        if abs(angle) <= math.pi / 6 + 1e-6 and value is not None and math.isfinite(value):
            if value < lower:
                raise ValueError("Forward return below the scanner's minimum range")
            if value <= upper:
                distances.append(value)
    if not distances:
        raise ValueError("No valid forward LaserScan returns")
    return min(distances)


def _yaw(q: dict[str, float]) -> float:
    x, y, z, w = (q[k] for k in "xyzw")
    norm = x * x + y * y + z * z + w * w
    if not math.isclose(norm, 1.0, abs_tol=0.01):
        raise ValueError("Invalid odometry quaternion")
    return math.atan2(2 * (w * z + x * y), norm - 2 * (y * y + z * z))


class RosbridgeBase:
    """Synchronous base for a forward-facing scan and time-synchronized ROS 2 odom."""

    def __init__(self, socket: Any, *, allow_motion: bool = False,
                 odom: str = "/odom", scan: str = "/scan", cmd_vel: str = "/cmd_vel"):
        self.socket = socket
        self.odom, self.scan, self.cmd_vel = odom, scan, cmd_vel
        if len({odom, scan, cmd_vel}) != 3:
            raise ValueError("Expected separate odometry, scan and velocity topics")
        self.allow_motion = allow_motion
        self._last: Feedback | None = None
        self._stamps: dict[str, float] = {}
        for topic, kind in ((odom, "nav_msgs/msg/Odometry"), (scan, "sensor_msgs/msg/LaserScan")):
            self._send(op="subscribe", topic=topic, type=kind, queue_length=1, throttle_rate=50)
        if allow_motion:
            self._send(op="advertise", topic=cmd_vel, type="geometry_msgs/msg/Twist")

    def _send(self, **data: Any) -> None:
        self.socket.send(json.dumps(data, allow_nan=False))

    def observe(self) -> Feedback:
        self._last = None
        deadline = time.monotonic() + MAX_SAMPLE_GAP_S
        pair = {}
        while len(pair) < 2:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Missing fresh odometry or scan")
            packet = json.loads(self.socket.recv(timeout=remaining))
            if packet.get("op") == "status" and packet.get("level") == "error":
                raise OSError("rosbridge reported a subscription or topic error")
            topic = packet.get("topic")
            if packet.get("op") != "publish" or topic not in (self.odom, self.scan):
                continue
            msg = packet["msg"]
            stamp = msg["header"]["stamp"]
            timestamp = stamp["sec"] + stamp["nanosec"] * 1e-9
            if not timestamp > self._stamps.get(topic, 0.0):
                continue
            self._stamps[topic] = timestamp
            pair[topic] = msg
        if any(abs(time.time() - t) > MAX_SAMPLE_GAP_S for t in self._stamps.values()):
            raise TimeoutError("Stale ROS 2 feedback or unsynchronized clocks")
        pose = pair[self.odom]["pose"]["pose"]
        p = pose["position"]
        self._last = Feedback(self._stamps[self.odom], p["x"], p["y"],
                              _yaw(pose["orientation"]), front_range(pair[self.scan]))
        return self._last

    def _publish(self, command: Velocity) -> None:
        self._send(op="publish", topic=self.cmd_vel, msg={
            "linear": {"x": command.linear, "y": 0.0, "z": 0.0},
            "angular": {"x": 0.0, "y": 0.0, "z": command.angular},
        })

    def step(self, command: Velocity) -> Feedback:
        if not self.allow_motion:
            raise PermissionError("ROS 2 connection is read-only")
        try:
            if self._last is None or any(
                abs(time.time() - t) > MAX_SAMPLE_GAP_S for t in self._stamps.values()
            ):
                raise TimeoutError("No fresh scan and odometry for this command")
            if command.linear > 0 and self._last.front_m <= STOP_M:
                raise ValueError("Forward path blocked")
            self._publish(command)
            return self.observe()
        except BaseException:
            self.stop()
            raise

    def stop(self) -> None:
        if self.allow_motion:
            self._publish(Velocity())
            self._last = None


@contextmanager
def rosbridge(url: str, *, allow_motion: bool = False, **topics: str) -> Iterator[RosbridgeBase]:
    """Close the WebSocket on exit. A separate motor-side watchdog is essential."""
    from websockets.exceptions import WebSocketException
    from websockets.sync.client import connect

    try:
        with connect(url, open_timeout=3, close_timeout=0.5) as socket:
            base = RosbridgeBase(socket, allow_motion=allow_motion, **topics)
            try:
                yield base
            finally:
                base.stop()
    except WebSocketException as exc:
        raise OSError("ROS 2 WebSocket unavailable or disconnected") from exc

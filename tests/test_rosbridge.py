"""ROS 2 packet semantics, using a local peer only. No hardware is addressed."""

from __future__ import annotations

import json
import math
import threading
import time
from typing import Any

import pytest

from homemate.control import Velocity
from homemate.control.rosbridge import RosbridgeBase, rosbridge


def _samples(*, age: float = 0, distance: float | None = 2.0) -> list[str]:
    sec, ns = divmod(time.time_ns() - int(age * 1e9), 1_000_000_000)
    header = {"stamp": {"sec": sec, "nanosec": ns}}
    pose = {"position": {"x": 3., "y": -1.8},
            "orientation": {"x": 0, "y": 0, "z": math.sqrt(.5), "w": math.sqrt(.5)}}
    scan = {"angle_min": -math.pi / 2, "angle_increment": math.pi / 2,
            "range_min": .05, "range_max": 10., "ranges": [.1, distance, .1]}
    return [
        json.dumps({"op": "publish", "topic": "/scan", "msg": {"header": header, **scan}}),
        json.dumps({"op": "publish", "topic": "/odom",
                    "msg": {"header": header, "pose": {"pose": pose}}}),
    ]


class Socket:
    def __init__(self, messages: list[str]) -> None:
        self.messages = messages
        self.sent: list[dict[str, Any]] = []

    def send(self, data: str) -> None:
        self.sent.append(json.loads(data))

    def recv(self, timeout: float) -> str:
        if not self.messages:
            raise TimeoutError
        return self.messages.pop(0)


def test_rosbridge_is_read_only_by_default() -> None:
    sock = Socket(_samples())
    base = RosbridgeBase(sock)
    obs = base.observe()
    assert obs.tile == (5, 3) and obs.yaw == pytest.approx(math.pi / 2)
    assert obs.front_m == 2
    with pytest.raises(PermissionError):
        base.step(Velocity(.1))
    base.stop()
    assert [m["op"] for m in sock.sent] == ["subscribe", "subscribe"]


def test_bad_scan_or_stale_time_prevents_driving() -> None:
    for packets, error in [(_samples(age=2), TimeoutError), (_samples(distance=None), ValueError),
                           (_samples(distance=.01), ValueError)]:
        sock = Socket(packets)
        base = RosbridgeBase(sock, allow_motion=True)
        with pytest.raises(error):
            base.observe()
        with pytest.raises(TimeoutError):
            base.step(Velocity(.1))
        assert sock.sent[-1]["msg"]["linear"]["x"] == 0


def test_drive_interlock_checks_front_range() -> None:
    sock = Socket(_samples(distance=.22))
    base = RosbridgeBase(sock, allow_motion=True)
    base.observe()
    with pytest.raises(ValueError, match="blocked"):
        base.step(Velocity(.1))
    assert [m["msg"]["linear"]["x"] for m in sock.sent if m["op"] == "publish"] == [0]


def test_sensor_stream_lost_while_moving() -> None:
    pair = _samples()
    sock = Socket(pair + pair)  # repeated timestamps are not fresh feedback
    base = RosbridgeBase(sock, allow_motion=True)
    base.observe()
    with pytest.raises(TimeoutError):
        base.step(Velocity(.1))
    assert [m["msg"]["linear"]["x"] for m in sock.sent if m["op"] == "publish"] == [.1, 0]


def test_rosbridge_websocket_roundtrip() -> None:
    server = pytest.importorskip("websockets.sync.server")
    received = []

    def peer(conn: Any) -> None:
        for _ in range(3):
            received.append(json.loads(conn.recv(timeout=3)))
        for data in _samples():
            conn.send(data)
        received.append(json.loads(conn.recv(timeout=3)))
        for data in _samples():
            conn.send(data)
        received.append(json.loads(conn.recv(timeout=3)))

    with server.serve(peer, "127.0.0.1", 0) as ws:
        thread = threading.Thread(target=ws.serve_forever, daemon=True)
        thread.start()
        url = f"ws://127.0.0.1:{ws.socket.getsockname()[1]}"
        with rosbridge(url, allow_motion=True) as base:
            base.observe()
            assert base.step(Velocity(.1, -.2)).front_m == 2
    thread.join(timeout=3)
    assert [p["topic"] for p in received] == ["/odom", "/scan", "/cmd_vel", "/cmd_vel", "/cmd_vel"]
    assert received[2]["type"] == "geometry_msgs/msg/Twist"
    assert received[3]["msg"]["linear"]["x"] == .1
    assert received[3]["msg"]["angular"]["z"] == -.2
    assert received[4]["msg"]["linear"]["x"] == received[4]["msg"]["angular"]["z"] == 0

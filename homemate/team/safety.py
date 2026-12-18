"""A one-shot, sensor-bound permit. No other component writes a robot command."""

from __future__ import annotations

import json
import math
from contextlib import contextmanager
from threading import Lock

from ..autonomy.react import MAX_ACTIONS, MAX_GRASPS, MAX_REPLANS
from ..autonomy.scene import STATIONS
from ..cross.protocol import valid_observation

MAX_FRAMES = 6
MAX_CHOICES = 6
OWNERS = {
    "visit_side": "navigation",
    "visit_kitchen": "navigation",
    "wait": "navigation",
    "detour": "navigation",
    "transport": "navigation",
    "change_view": "navigation",
    "grasp": "manipulation",
    "place": "manipulation",
    "recover": "manipulation",
    "inspect": "perception",
    "decline": "reflection",
}


def fresh(frame, task, now):
    if not frame or frame.get("target") != task.at or frame.get("stamp") != now:
        return False
    if (
        frame.get("view") not in ("front_rgb", "review_rgb")
        or frame.get("pose") != task.target
    ):
        return False
    try:
        return frame["mode"] == "cross" and valid_observation(frame)
    except (KeyError, TypeError, IndexError, ValueError):
        return False


def check(proposal, task, status, now, latest, frames, holding, options):
    tool = proposal["tool"]
    if tool not in OWNERS or tool not in options or proposal["owner"] != OWNERS[tool]:
        return "illegal_skill"
    if task.status != "active" or not 1 <= proposal["step"] <= MAX_ACTIONS:
        return "expired_episode"
    if not math.isfinite(now) or proposal["stamp"] != now:
        return "stale_odometry"
    if (
        not status
        or len(status) != 6
        or status[0] != 3
        or status[3]
        or status[4] & 3 != 1
        or status[5]
    ):
        return "h743_interlock"
    if holding != task.carrying or (
        holding and tool not in ("place", "transport", "detour", "wait")
    ):
        return "load_mismatch"
    if tool in ("place", "transport") and not holding:
        return "empty_gripper"
    if task.missed != (tool == "recover"):
        return "unsafe_recovery"
    if tool in ("detour", "wait") and (not task.pending or task.replans >= MAX_REPLANS):
        return "route_limit"
    if tool in ("inspect", "change_view") and (
        task.at not in STATIONS or frames >= MAX_FRAMES
    ):
        return "view_limit"
    if tool in ("change_view", "decline", "grasp") and not fresh(latest, task, now):
        return "stale_or_unverified_target"
    if tool == "change_view" and latest["view"] != "front_rgb":
        return "view_limit"
    if tool == "grasp":
        if task.attempts >= MAX_GRASPS or task.at not in STATIONS:
            return "retry_limit"
        if not task.target or not latest.get("ok"):
            return "stale_or_unverified_target"
        p = task.target
        if not (
            len(p.get("xyz", ())) == 3
            and p["xyz"][:2] == p.get("xy")
            and 84 <= p["gap_mm"] <= 100
            and p["yaw_rad"] is not None
            and abs(p["yaw_rad"]) <= 0.72
            and 0 <= p["tilt_deg"] <= 5
            and 0.425 <= p["xyz"][2] <= 0.445
            and math.dist(p["xy"], STATIONS[task.at][1]) <= 0.06
        ):
            return "unsafe_pose"
    return "ok"


class Arbiter:
    """Private ROS 2 proposal topic and Trigger service. Service never moves the robot."""

    def __init__(self, base, node):
        from std_msgs.msg import String
        from std_srvs.srv import Trigger

        self.base = base
        self.lock = Lock()
        self.proposal = None
        self.received = None
        self.approved = False
        self.last = 0
        self.pub = base.node.create_publisher(String, "team/proposal", 1)
        self.sub = node.create_subscription(String, "team/proposal", self.receive, 1)
        self.service = node.create_service(Trigger, "team/authorize", self.authorize)
        self.client = base.node.create_client(Trigger, "team/authorize")
        base.wait(
            lambda: (
                self.client.service_is_ready() and self.pub.get_subscription_count() > 0
            ),
            5.0,
        )

    def receive(self, msg):
        if self.proposal is not None and msg.data == self.proposal:
            self.received = msg.data

    def authorize(self, req, res):
        res.success = False
        res.message = "unbound_request"
        if self.received is None or self.received != self.proposal or self.approved:
            return res
        self.received = None
        reason = self.validate()
        res.success = self.approved = reason == "ok"
        res.message = self.proposal if res.success else reason
        return res

    @contextmanager
    def permit(self, proposal, validate):
        from std_msgs.msg import String
        from std_srvs.srv import Trigger

        if not self.lock.acquire(blocking=False):
            raise ValueError("actuator_busy")
        try:
            if proposal["step"] <= self.last:
                raise ValueError("replayed_action")
            self.last = proposal["step"]
            self.validate = validate
            self.proposal = json.dumps(proposal, sort_keys=True, allow_nan=False)
            self.pub.publish(String(data=self.proposal))
            self.base.wait(lambda: self.received == self.proposal)
            call = self.client.call_async(Trigger.Request())
            self.base.wait(call.done)
            res = call.result()
            if not res.success:
                raise ValueError(res.message)
            if not self.approved or res.message != self.proposal or validate() != "ok":
                raise ValueError("permit_invalidated")
            yield
        finally:
            self.received = self.proposal = self.validate = None
            self.approved = False
            self.lock.release()

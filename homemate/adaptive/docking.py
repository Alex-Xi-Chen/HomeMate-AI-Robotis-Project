"""One short, sensor-controlled approach under a change_view permit."""

from __future__ import annotations

import math

from ..control.drive import Velocity
from ..manipulation import ManipulationError
from ..team.agents import MAX_PICK_REACH_M, forward_reach

TARGET_M = 0.53
BRAKE_M = 0.006
MIN_RANGE_M = 0.332
MAX_ADVANCE_M = 0.050
SPEED = 0.035
PERIOD_S = 0.05


def shift(base, frame):
    start = base.observe()
    if (
        frame["stamp"] != start.time_s
        or not math.dist(frame["odom"], (start.x, start.y, start.yaw)) <= 1e-9
        or frame["view"] != "front_rgb"
        or not frame["ok"]
    ):
        raise ManipulationError("stale_docking_view")
    distance = forward_reach(frame)
    if not MAX_PICK_REACH_M < distance <= TARGET_M + MAX_ADVANCE_M + 0.01:
        raise ManipulationError("unreachable_for_review")
    budget = min(MAX_ADVANCE_M, distance - TARGET_M)
    last = None
    try:
        for _ in range(36):
            now = base.observe()
            if last is not None and not math.isclose(
                now.time_s - last, PERIOD_S, abs_tol=1e-8
            ):
                raise ManipulationError("stale_docking_feedback")
            last = now.time_s
            if abs(math.remainder(now.yaw + math.pi / 2, math.tau)) > 0.04:
                raise ManipulationError("misaligned_for_review")
            if now.front_m <= MIN_RANGE_M + BRAKE_M + SPEED * PERIOD_S:
                break
            if math.hypot(now.x - start.x, now.y - start.y) >= budget - BRAKE_M:
                break
            base.step(Velocity(SPEED, 0))
        else:
            raise ManipulationError("docking_timeout")
    finally:
        base.stop()
    end = base.observe()
    travel = math.hypot(end.x - start.x, end.y - start.y)
    if end.front_m < MIN_RANGE_M or travel > MAX_ADVANCE_M or end.y >= start.y:
        raise ManipulationError("docking_limit")
    return {
        "event": "view_ready",
        "target": frame["target"],
        "advance_m": start.y - end.y,
        "travel_m": travel,
        "initial_reach_m": distance,
        "final_range_m": end.front_m,
    }

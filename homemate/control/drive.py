"""Metric velocity control for HomeMate's grid paths, independent of the backend."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Protocol

from ..planning.navigator import Coord

TILE_M = 0.60
MAX_LINEAR = 0.35
MAX_ANGULAR = 1.4
STOP_M = 0.30
TOLERANCE_M = 0.035
# Leave 1 cm for motion as the wheel servos settle after a zero command.
BRAKE_AT_M = TOLERANCE_M - 0.010
MAX_SAMPLE_GAP_S = 0.35


def tile_xy(tile: Coord) -> tuple[float, float]:
    """Tile (0, 0) is the origin. East is +X and north is +Y."""
    return tile[0] * TILE_M, -tile[1] * TILE_M


@dataclass(frozen=True)
class Velocity:
    """Forward speed (m/s) and counterclockwise yaw rate (rad/s)."""

    linear: float = 0.0
    angular: float = 0.0

    def __post_init__(self) -> None:
        if not (0 <= self.linear <= MAX_LINEAR and abs(self.angular) <= MAX_ANGULAR):
            raise ValueError("Velocity outside the forward-only base limits")


@dataclass(frozen=True)
class Feedback:
    time_s: float
    x: float
    y: float
    yaw: float
    front_m: float

    def __post_init__(self) -> None:
        if not all(map(math.isfinite, (self.time_s, self.x, self.y, self.yaw, self.front_m))):
            raise ValueError("Non-finite base feedback")
        if self.front_m < 0:
            raise ValueError("Negative range")

    @property
    def tile(self) -> Coord:
        return round(self.x / TILE_M), round(-self.y / TILE_M)

    def distance(self, tile: Coord) -> float:
        return math.dist((self.x, self.y), tile_xy(tile))


class MobileBase(Protocol):
    """One step applies a bounded command and waits for the next sensor sample."""

    def observe(self) -> Feedback: ...
    def step(self, command: Velocity) -> Feedback: ...
    def stop(self) -> None: ...


def _corners(path: Sequence[Coord]) -> list[Coord]:
    """Keep turns and the final dock. Never cut diagonally across a wall."""
    points = []
    previous = None
    for a, b in pairwise(path):
        delta = b[0] - a[0], b[1] - a[1]
        if sum(map(abs, delta)) != 1:
            raise ValueError("Expected a four-connected grid path")
        if previous is not None and previous != delta:
            points.append(a)
        previous = delta
    points.append(path[-1])
    return points


def command_for(state: Feedback, target: Coord) -> Velocity:
    x, y = tile_xy(target)
    error = math.remainder(math.atan2(y - state.y, x - state.x) - state.yaw, math.tau)
    yaw_rate = max(-MAX_ANGULAR, min(MAX_ANGULAR, 3.5 * error))
    speed = min(MAX_LINEAR, 1.8 * state.distance(target)) if abs(error) < 0.18 else 0.0
    return Velocity(speed, yaw_rate)


@dataclass(frozen=True)
class DriveResult:
    status: str
    last: Feedback
    steps: int
    elapsed_s: float
    travelled_m: float
    error_m: float


@dataclass
class Drive:
    """Follow an A* path using the measured pose. No simulator state is read here."""

    base: MobileBase
    timeout_s: float = 90.0
    on_sample: Callable[[Feedback, Velocity], None] | None = None
    policy: Callable[[Feedback, Coord], Velocity] = command_for

    def follow(self, path: Sequence[Coord]) -> DriveResult:
        try:
            if not path or not (0 < self.timeout_s < math.inf):
                raise ValueError("Expected a path and a positive finite time budget")
            points = _corners(path)
            state = self.base.observe()
            started = state.time_s
            steps = 0
            distance = 0.0
            current = 0
            while True:
                if steps == 0 and state.tile != path[0]:
                    status = "start_mismatch"
                    break
                while current < len(points) and state.distance(points[current]) <= BRAKE_AT_M:
                    current += 1
                if current == len(points):
                    status = "arrived"
                    break
                if state.time_s - started >= self.timeout_s:
                    status = "timeout"
                    break
                cmd = self.policy(state, points[current])
                if cmd.linear > 0 and state.front_m <= STOP_M:
                    status = "blocked"
                    break
                if self.on_sample:
                    self.on_sample(state, cmd)
                prev = state
                state = self.base.step(cmd)
                steps += 1
                if not 0 < state.time_s - prev.time_s <= MAX_SAMPLE_GAP_S:
                    state = prev
                    status = "stale_feedback"
                    break
                distance += math.hypot(state.x - prev.x, state.y - prev.y)
        finally:
            self.base.stop()
        if status != "stale_feedback":
            # Account for coasting after the last command.
            stopped = self.base.observe()
            distance += math.hypot(stopped.x - state.x, stopped.y - state.y)
            state = stopped
            if status == "arrived" and state.distance(path[-1]) > TOLERANCE_M:
                status = "outside_tolerance"
        if self.on_sample:
            self.on_sample(state, Velocity())
        return DriveResult(status, state, steps, state.time_s - started,
                           distance, state.distance(path[-1]))

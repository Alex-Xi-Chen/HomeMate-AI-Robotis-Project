"""The control contract and stop conditions run without MuJoCo or ROS."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from homemate.control import Drive, Feedback, Velocity, tile_xy
from homemate.control.drive import MAX_ANGULAR, MAX_LINEAR, command_for
from homemate.control.mujoco_base import TRACK, WHEEL_RADIUS, wheel_rates


class StationaryBase:
    def __init__(self, dt: float = 0.05, front: float = 4.0) -> None:
        self.dt = dt
        self.state = Feedback(0, *tile_xy((5, 3)), 0, front)
        self.commands: list[Velocity] = []

    def observe(self) -> Feedback:
        return self.state

    def step(self, command: Velocity) -> Feedback:
        self.commands.append(command)
        self.state = replace(self.state, time_s=self.state.time_s + self.dt)
        return self.state

    def stop(self) -> None:
        self.commands.append(Velocity())


def test_axes_and_differential_drive() -> None:
    assert tile_xy((1, 2)) == (0.6, -1.2)
    state = Feedback(0, 0, 0, 0, 4)
    assert command_for(state, (3, 0)) == Velocity(MAX_LINEAR, 0)
    assert command_for(state, (0, 2)) == Velocity(0, -MAX_ANGULAR)
    left, right = wheel_rates(Velocity(.2, .5))
    assert (left + right) * WHEEL_RADIUS / 2 == pytest.approx(.2)
    assert (right - left) * WHEEL_RADIUS / TRACK == pytest.approx(.5)
    assert command_for(replace(state, yaw=-math.pi + .01), (-1, 0)).angular < 0


@pytest.mark.parametrize("v,w", [(-.1, 0), (.5, 0), (0, -2), (math.nan, 0), (0, math.inf)])
def test_reject_invalid_commands(v: float, w: float) -> None:
    with pytest.raises(ValueError):
        Velocity(v, w)


@pytest.mark.parametrize("dt,front,reason", [
    (0.05, 4, "timeout"), (0.05, .25, "blocked"),
    (0, 4, "stale_feedback"), (.6, 4, "stale_feedback"),
])
def test_no_false_arrival(dt: float, front: float, reason: str) -> None:
    base = StationaryBase(dt, front)
    result = Drive(base, timeout_s=.10).follow([(5, 3), (6, 3)])
    assert result.status == reason and result.last.tile == (5, 3)
    assert result.travelled_m == 0 and base.commands[-1] == Velocity()
    if reason == "blocked":
        assert base.commands == [Velocity()]


def test_start_mismatch_and_bad_path_never_move() -> None:
    base = StationaryBase()
    assert Drive(base).follow([(2, 2), (3, 2)]).status == "start_mismatch"
    with pytest.raises(ValueError):
        Drive(base).follow([(5, 3), (6, 4)])
    assert base.commands == [Velocity(), Velocity()]


def test_stop_on_interrupted_control() -> None:
    class Interrupted(StationaryBase):
        def step(self, command: Velocity) -> Feedback:
            super().step(command)
            raise KeyboardInterrupt

    base = Interrupted()
    with pytest.raises(KeyboardInterrupt):
        Drive(base).follow([(5, 3), (6, 3)])
    assert base.commands[0].linear > 0 and base.commands[-1] == Velocity()

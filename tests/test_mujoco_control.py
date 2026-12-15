"""Integration through the existing skill dispatcher, with real wheel contacts."""

from __future__ import annotations

import json
from itertools import pairwise
from pathlib import Path

import pytest

from homemate.action.skills import Skills
from homemate.cognition.tools import dispatch_tool
from homemate.control import Drive, Velocity
from homemate.control.__main__ import main
from homemate.control.drive import TOLERANCE_M
from homemate.control.mujoco_base import MujocoBase
from homemate.perception.emotion import MockEmotionDetector
from homemate.planning.costmap import astar_costmap
from homemate.world.apartment import Apartment
from homemate.world.entities import Owner, Robot
from homemate.world.iot import IoTNetwork

pytest.importorskip("mujoco", reason="Install requirements-control.txt for 3D tests")


def test_full_coffee_delivery(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    trace = tmp_path / "coffee.jsonl"
    assert main(["--trace", str(trace)]) == 0
    result = json.loads(capsys.readouterr().out)
    nav, brew, pickup, give = [event["output"] for event in result["events"]]
    assert nav["drive"]["status"] == "arrived" and nav["drive"]["steps"] > 100
    assert nav["drive"]["error_m"] <= TOLERANCE_M
    assert brew["state"]["brewing"] and pickup["picked_up"] == "coffee"
    assert give["delivered"] == ["coffee"] and result["tile"] == [4, 3]
    rows = [json.loads(line) for line in trace.read_text().splitlines()]
    assert rows[-1]["cmd_vel"] == {"linear": 0, "angular": 0}
    assert any(abs(row["cmd_vel"]["angular"]) > 0.5 for row in rows)
    assert any(row["phase"] == "brewing" for row in rows)
    for a, b in pairwise(rows):
        assert b["time_s"] >= a["time_s"]
        assert abs(b["x"] - a["x"]) < .03 and abs(b["y"] - a["y"]) < .03


def test_obstacle_stops_drive_and_prevents_actuation() -> None:
    apt = Apartment()
    robot = Robot(*apt.room("living_room").center)
    sim = MujocoBase(apt, robot.pos, obstacles=((12, 3),))
    iot = IoTNetwork.default()
    skills = Skills(apt, robot, Owner(4, 5), iot, MockEmotionDetector(), drive=Drive(sim))
    result = dispatch_tool(skills, "set_device", {"device_id": "coffee.kitchen", "action": "brew"})
    assert not result["ok"] and result["error"] == "blocked"
    assert 0.17 < sim.observe().front_m <= .30
    assert robot.pos == (11, 3) == sim.observe().tile
    assert not iot.get("coffee.kitchen").state["brewing"]
    assert not skills.pending_path and not sim.data.ctrl.any()
    assert skills.get_robot_state()["drive"]["status"] == "blocked"
    iot.get("coffee.kitchen").state["cups"] = 1
    assert not skills.pickup_item("coffee.kitchen")["ok"]
    assert not skills.inventory and iot.get("coffee.kitchen").state["cups"] == 1


def test_wheel_actuation_and_stop() -> None:
    base = MujocoBase(Apartment(), (5, 3))
    before = base.observe()
    for _ in range(20):
        base.step(Velocity(.3, 0))
    base.stop()
    after = base.observe()
    assert .27 < after.x - before.x < .32
    assert abs(after.y - before.y) < .01
    assert abs(base.data.qvel[0]) < .01
    for _ in range(20):
        base.step(Velocity(0, 1.0))
    assert .8 < base.observe().yaw < 1.1
    base.stop()


def test_long_straight_route_with_braking_margin() -> None:
    apt = Apartment()
    start = apt.room("living_room").center
    goal = apt.room("kitchen").center
    base = MujocoBase(apt, start)
    result = Drive(base).follow(astar_costmap(apt, start, goal).path)
    assert result.status == "arrived"
    assert result.error_m == base.observe().distance(goal) <= TOLERANCE_M


def test_brewing_rejects_stale_feedback_before_inspection() -> None:
    from homemate.control.mission import run_mission

    apt = Apartment()
    robot = Robot(*apt.room("living_room").center)
    base = MujocoBase(apt, robot.pos)
    skills = Skills(apt, robot, Owner(4, 5), IoTNetwork.default(), MockEmotionDetector(),
                    drive=Drive(base))

    def freeze_brewing(phase: str) -> None:
        if phase == "brewing":
            base.step = lambda command: base.observe()

    with pytest.raises(TimeoutError, match="Stale base feedback"):
        run_mission(skills, on_phase=freeze_brewing,
                    inspect_cup=lambda: pytest.fail("inspected without fresh feedback"))
    assert not base.data.ctrl.any()
    assert not skills.inventory

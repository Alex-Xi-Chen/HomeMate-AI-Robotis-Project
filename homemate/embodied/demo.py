"""Run the real skill chain with a configurable drive and an RGB pickup check."""

from __future__ import annotations

import json
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path

import numpy as np
from PIL import Image

from ..action.skills import Skills
from ..control.drive import Drive, Feedback, Velocity, command_for
from ..control.mission import COFFEE, run_mission
from ..control.mujoco_base import MujocoBase
from ..perception.emotion import MockEmotionDetector
from ..robot.kinematics import device_tile
from ..world.apartment import Apartment
from ..world.entities import Owner, Robot
from ..world.iot import IoTNetwork
from .policy import WaypointPolicy
from .station import add_station, capture, clear_station

SCENES = ("mug", "apple", "empty", "blocked")


def build_scene(home: Apartment, station: tuple[int, int], owner: Owner, scene: str) -> MujocoBase:
    if scene not in SCENES:
        raise ValueError(f"Unknown scene {scene}")
    blocked = scene == "blocked"
    return MujocoBase(
        home,
        home.room("living_room").center,
        obstacles=((12, 3),) if blocked else (),
        markers=(station, owner.pos),
        setup_scene=lambda root: add_station(root, station, "mug" if blocked else scene),
    )


def run_episode(
    scene: str,
    output: Path,
    verify: Callable[[np.ndarray], dict],
    actor: WaypointPolicy | None,
    *,
    ros2: bool = False,
    planner=None,
) -> dict:
    """One run writes sensor data, the exact inspected RGB image and the task result."""
    home, iot, owner = Apartment(), IoTNetwork.default(), Owner(4, 5)
    robot = Robot(*home.room("living_room").center)
    if planner is not None:
        from ..manipulation.scene import build_sim

        ros2 = True
        sim = build_sim(home, scene)
    else:
        sim = build_scene(home, device_tile(home, iot.get(COFFEE)), owner, scene)
    arm = None
    output.mkdir(parents=True, exist_ok=True)
    phase = ""
    inspection = None
    with ExitStack() as stack:
        trace = stack.enter_context((output / "trace.jsonl").open("w", encoding="utf-8"))
        if ros2:
            from .ros2 import ros2_simulation

            base, physics = stack.enter_context(ros2_simulation(sim))
        else:
            base = sim
            stack.callback(sim.stop)

        def set_phase(name: str) -> None:
            nonlocal phase
            phase = name
            if name == "deliver_item" and arm is None:
                clear_station(sim)

        def sample(state: Feedback, command: Velocity) -> None:
            row = {"phase": phase, **asdict(state), "cmd_vel": asdict(command)}
            if arm is not None:
                row["arm"] = arm.telemetry()
            trace.write(json.dumps(row, allow_nan=False) + "\n")
            if arm is not None:
                arm.monitor(phase, row["arm"])

        def inspect() -> dict:
            nonlocal inspection
            if ros2:
                physics.publish_image()
                rgb = base.image()
            else:
                rgb = capture(sim)
            Image.fromarray(rgb).save(output / "camera.png")
            sample(base.observe(), Velocity())
            inspection = verify(rgb)
            return inspection

        if planner is not None:
            from ..manipulation.servo import Servo

            arm = Servo(physics, base, planner, sample, set_phase)
        drive = Drive(base, policy=actor if actor is not None else command_for, on_sample=sample)
        skills = Skills(home, robot, owner, iot, MockEmotionDetector(), drive=drive, arm=arm)
        result = run_mission(skills, on_phase=set_phase, inspect_cup=inspect)
        if arm is not None:
            from ..manipulation.model import NAMES

            if not arm.holding and not result["ok"]:
                skills.inventory.clear()
            result["manipulation"] = {**arm.metrics, "plans": len(arm.plans)}
            record = {"planner": "MoveIt 2 / OMPL RRTConnect", "joints": NAMES, "segments": arm.plans}
            (output / "plans.json").write_text(
                json.dumps(record, allow_nan=False) + "\n", encoding="utf-8"
            )
        if ros2:
            result["ros2_messages"] = base.counts.copy()
        result.update(
            scene=scene,
            controller="ppo" if actor is not None else "classic",
            transport="ros2" if ros2 else "direct",
            inspection=inspection,
            inventory=skills.inventory,
            elapsed_s=base.observe().time_s,
        )
        if result["ok"]:
            status = "delivered"
        elif inspection is not None and not inspection["ok"]:
            status = "visual_rejection"
        else:
            status = result["events"][-1]["output"].get("error", "failed")
        result["status"] = status
        (output / "result.json").write_text(
            json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        return result


def expected_outcome(result: dict) -> bool:
    """Check the suite independently from the mission. A rejected pickup is not a delivery."""
    scene = result["scene"]
    tools = [e["tool"] for e in result["events"]]
    if scene == "blocked":
        return result["status"] == "blocked" and tools == ["navigate_to_device"]
    inspection = result["inspection"]
    if not inspection or inspection["label"] != scene:
        return False
    if scene == "mug":
        if "manipulation" in result and not result["manipulation"]["placed"]:
            return False
        return result["status"] == "delivered" and tools[-2:] == ["pickup_item", "deliver_item"]
    return (
        result["status"] == "visual_rejection"
        and not result["inventory"]
        and "pickup_item" not in tools
        and "deliver_item" not in tools
    )

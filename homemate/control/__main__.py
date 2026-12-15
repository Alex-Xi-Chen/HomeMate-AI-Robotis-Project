"""Run a MuJoCo delivery, navigate to a dock, or inspect ROS 2 feedback."""

from __future__ import annotations

import argparse
import json
import sys
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..action.skills import Skills
from ..perception.emotion import MockEmotionDetector
from ..robot.kinematics import device_tile
from ..world.apartment import Apartment
from ..world.entities import Owner, Robot
from ..world.iot import IoTNetwork
from .drive import Drive, Feedback, Velocity
from .mission import COFFEE, run_mission
from .mujoco_base import MujocoBase


def simulate(args: argparse.Namespace) -> dict[str, Any]:
    apt = Apartment()
    robot = Robot(*apt.room("living_room").center)
    owner = Owner(4, 5)
    iot = IoTNetwork.default()
    target = iot.get(args.device or COFFEE)
    base = MujocoBase(apt, robot.pos, obstacles=((12, 3),) if args.block_door else (),
                      markers=(device_tile(apt, target), owner.pos))
    with ExitStack() as stack:
        trace = None
        if args.trace:
            args.trace.parent.mkdir(parents=True, exist_ok=True)
            trace = stack.enter_context(args.trace.open("w", encoding="utf-8"))
        viewer = None
        if args.view:
            from .view import open_view

            viewer = stack.enter_context(open_view(base))
        phase = ""

        def set_phase(name: str) -> None:
            nonlocal phase
            phase = name

        def sample(state: Feedback, command: Velocity) -> None:
            if trace:
                row = {"phase": phase, **asdict(state), "cmd_vel": asdict(command)}
                trace.write(json.dumps(row, allow_nan=False) + "\n")
            if viewer:
                viewer(state, command, phase)

        drive = Drive(base, on_sample=sample)
        skills = Skills(apt, robot, owner, iot, MockEmotionDetector(), drive=drive)
        return run_mission(skills, args.device, set_phase)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=[d.device_id for d in IoTNetwork.default().list()],
                        help="Navigate only. Default mission is a full coffee delivery.")
    parser.add_argument("--block-door", action="store_true",
                        help="Put an unplanned obstacle in the kitchen doorway.")
    parser.add_argument("--view", action="store_true", help="Open the interactive MuJoCo viewer.")
    parser.add_argument("--trace", type=Path, help="Write simulated feedback/commands as JSONL.")
    parser.add_argument("--rosbridge", metavar="URL", help="Read one ROS 2 sample without driving.")
    args = parser.parse_args(argv)
    if args.rosbridge and (args.view or args.trace or args.device or args.block_door):
        parser.error("--rosbridge is a read-only probe, incompatible with simulation flags")
    try:
        if args.rosbridge:
            from .rosbridge import rosbridge

            with rosbridge(args.rosbridge) as base:
                result = {"ok": True, "feedback": asdict(base.observe())}
        else:
            result = simulate(args)
    except ImportError as exc:
        parser.error(f"{exc}. Install with python -m pip install -r requirements-control.txt")
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError) as exc:
        result = {"ok": False, "error": str(exc)}
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

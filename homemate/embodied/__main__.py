"""Coffee delivery using a PPO controller, a local CLIP model and optional ROS 2."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .demo import SCENES, expected_outcome, run_episode
from .fetch import DEFAULT_DIR
from .policy import CHECKPOINT, WaypointPolicy
from .vision import CupVerifier


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", choices=(*SCENES, "all"), default="mug")
    parser.add_argument(
        "--arm",
        action="store_true",
        help="Use MoveIt 2 and the physical MuJoCo gripper. Includes ROS 2.",
    )
    parser.add_argument("--ros2", action="store_true", help="Private native ROS 2 simulation topics")
    parser.add_argument("--policy", choices=("classic", "ppo"), default="ppo")
    parser.add_argument("--actor", type=Path, default=CHECKPOINT)
    parser.add_argument("--clip-dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if args.out is None:
        args.out = Path("runs/physical" if args.arm else "runs/embodied")
    if args.ros2 or args.arm:
        os.environ.setdefault("ROS_AUTOMATIC_DISCOVERY_RANGE", "OFF")
    if args.arm:
        os.environ.setdefault("ROS_LOG_DIR", str(args.out.resolve() / "ros_logs"))
        if (Path(sys.prefix) / "share/ament_index").exists():
            os.environ.setdefault("AMENT_PREFIX_PATH", sys.prefix)
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        os.environ.setdefault("MUJOCO_GL", "egl")
    if sys.platform.startswith("linux") and not os.access(Path.home(), os.W_OK):
        # Mesa and ONNX Runtime need a writable cache on managed cloud machines.
        os.environ.setdefault("XDG_CACHE_HOME", str(args.out.resolve() / ".cache"))
    suite = args.scene == "all"
    scenes = SCENES if suite else (args.scene,)
    passed = True
    planner = None
    try:
        actor = WaypointPolicy(args.actor) if args.policy == "ppo" else None
        verify = CupVerifier(args.clip_dir)
        if args.arm:
            from ..manipulation.model import SRDF, urdf
            from ..manipulation.planner import Planner

            planner = Planner()
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / "homemate.urdf").write_text(urdf(), encoding="utf-8")
            (args.out / "homemate.srdf").write_text(SRDF, encoding="utf-8")
        for scene in scenes:
            directory = args.out / scene
            result = run_episode(scene, directory, verify, actor, ros2=args.ros2, planner=planner)
            expected = expected_outcome(result)
            passed &= expected if suite else result["ok"]
            print(
                json.dumps(
                    {
                        "output": str(directory),
                        "matches_expected": expected,
                        **({"manipulation": result["manipulation"]} if args.arm else {}),
                        **{
                            k: result[k]
                            for k in (
                                "scene",
                                "controller",
                                "transport",
                                "status",
                                "inspection",
                                "elapsed_s",
                            )
                        },
                    },
                    allow_nan=False,
                )
            )
    except (ImportError, ValueError, OSError) as exc:
        parser.error(str(exc))
    finally:
        if planner is not None:
            planner.close()
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())

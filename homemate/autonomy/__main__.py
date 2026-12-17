"""White mug search, contact recovery and delivery in MuJoCo (simulation only)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .react import DEFAULT_GOAL, Rules
from .scene import SCENARIOS


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scenario", choices=[*SCENARIOS, "all"], default="recovery")
    ap.add_argument("--agent", choices=["qwen", "rules"], default="qwen")
    ap.add_argument("--goal", default=DEFAULT_GOAL)
    ap.add_argument("--out", type=Path, default=Path("runs/autonomy"))
    args = ap.parse_args()
    os.environ["ROS_AUTOMATIC_DISCOVERY_RANGE"] = "OFF"
    os.environ.setdefault("ROS_LOG_DIR", str(args.out.resolve() / "ros"))
    os.environ.setdefault("XDG_CACHE_HOME", str(args.out.resolve() / ".cache"))
    if (Path(sys.prefix) / "share/ament_index").exists():
        os.environ.setdefault("AMENT_PREFIX_PATH", sys.prefix)
    if sys.platform.startswith("linux") and not os.getenv("DISPLAY"):
        os.environ.setdefault("MUJOCO_GL", "egl")

    from ..embodied.vision import CupVerifier
    from ..manipulation.planner import Planner
    from .mission import dump, run
    from .qwen import Qwen
    from .verify import validate

    policy = Qwen() if args.agent == "qwen" else Rules()
    verify = CupVerifier()
    suite = args.scenario == "all"
    planner = Planner()
    report = []
    try:
        for name in SCENARIOS if suite else [args.scenario]:
            path = args.out / name
            result = run(name, path, planner, verify, policy, args.goal)
            checked = validate(path)
            print(name, result["status"], checked, flush=True)
            report.append(checked)
            if not suite:
                return 0 if result["delivered"] and checked["passed"] else 1
        dump(args.out / "suite.json", report)
    finally:
        planner.close()
    return 0 if all(row["passed"] for row in report) else 1


if __name__ == "__main__":
    raise SystemExit(main())

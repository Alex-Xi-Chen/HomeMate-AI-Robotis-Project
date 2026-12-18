"""White mug search, contact recovery and delivery in MuJoCo (simulation only)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .react import DEFAULT_GOAL, Rules
from .scene import SCENARIOS


def main(*, rgbd=False, cross=False, aligned=False):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scenario", choices=[*SCENARIOS, "all"], default="recovery")
    ap.add_argument("--agent", choices=["qwen", "rules"], default="qwen")
    ap.add_argument("--goal", default=DEFAULT_GOAL)
    default_out = "runs/rgbd/delivery" if rgbd else "runs/autonomy"
    if aligned:
        default_out = "runs/ablation/delivery"
    ap.add_argument(
        "--out",
        type=Path,
        default=Path("runs/cross/delivery" if cross else default_out),
    )
    if aligned:
        ap.add_argument("--mode", choices=["self", "cross"], default="cross")
        ap.add_argument("--weights", type=Path, help="Directory of aligned checkpoints")
    elif cross:
        ap.add_argument(
            "--weights", type=Path, help="Trained cross-attention NPZ checkpoint"
        )
    elif rgbd:
        ap.add_argument(
            "--weights", type=Path, help="Directory of trained PointNet++ .npz files"
        )
        ap.add_argument("--variant", choices=["msg", "ssg"], default="msg")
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
    detector = None
    cases = SCENARIOS
    if rgbd:
        from ..rgbd.fixtures import deliveries

        cases = deliveries()
        if aligned:
            from ..ablation.perception import AlignedDetector

            detector = AlignedDetector(args.mode, args.weights)
        elif cross:
            from ..cross.perception import CrossDetector

            detector = CrossDetector(args.weights)
        else:
            from ..rgbd.perception import Detector

            detector = Detector("fusion", variant=args.variant, weights=args.weights)
    verify = CupVerifier() if detector is None else None
    suite = args.scenario == "all"
    planner = Planner()
    report = []
    try:
        for name in cases if suite else [args.scenario]:
            path = args.out / name
            result = run(
                name,
                path,
                planner,
                verify,
                policy,
                args.goal,
                case=cases[name],
                detector=detector,
            )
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

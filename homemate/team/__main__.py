"""HomeMate multi-agent controller and paired, simulation-only comparisons."""

from __future__ import annotations

import argparse
import resource
import time
from functools import partial
from pathlib import Path

from ..autonomy.mission import dump, run
from ..autonomy.react import DEFAULT_GOAL, Rules
from ..rgbd.benchmark import setup
from .memory import World
from .scenes import MODES, cases


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=MODES, default="D")
    ap.add_argument("--scenario", choices=[*cases(), "all"], default="recovery")
    ap.add_argument("--policy", choices=("llama", "qwen", "rules"), default="qwen")
    ap.add_argument("--out", type=Path, default=Path("runs/team"))
    ap.add_argument("--goal", default=DEFAULT_GOAL)
    args = ap.parse_args()
    root = args.out / args.mode
    if args.scenario == "all" and (root / "world.sqlite").exists():
        ap.error("Use a fresh --out directory to start a benchmark with empty memory.")
    setup(root)
    from ..autonomy.qwen import Qwen
    from ..manipulation.planner import Planner
    from .navigation import navfn
    from .perception import Sensors
    from .runtime import TeamEpisode

    navfn()

    if args.policy == "llama":
        from ..imitation.supervisor import LlamaSupervisor

        policy = LlamaSupervisor()
    else:
        policy = Qwen() if args.policy == "qwen" else Rules()
    sensors = Sensors()
    planner = Planner()
    try:
        for name, case in cases().items():
            if name != args.scenario and args.scenario != "all":
                continue
            folder = root / name
            detail = {}
            memory = (
                World(root / "world.sqlite", args.goal)
                if args.mode in ("C", "D")
                else None
            )
            factory = partial(TeamEpisode, mode=args.mode, world=memory, report=detail)
            start = time.perf_counter()
            cpu = time.process_time()
            try:
                result = run(
                    name,
                    folder,
                    planner,
                    None,
                    policy,
                    args.goal,
                    case=case,
                    detector=sensors,
                    episode_factory=factory,
                )
            finally:
                if memory:
                    memory.close()
            detail.update(
                wall_s=time.perf_counter() - start,
                cpu_s=time.process_time() - cpu,
                peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
            result["team"] = detail
            dump(folder / "result.json", result)
            print(
                "RESULT",
                args.mode,
                name,
                result["status"],
                result["elapsed_s"],
                detail.get("error", ""),
                flush=True,
            )
    finally:
        planner.close()
        if args.policy == "llama":
            policy.close()


if __name__ == "__main__":
    main()

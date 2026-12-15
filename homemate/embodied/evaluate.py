"""Paired tests of PPO and the proportional controller on full apartment routes."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from pathlib import Path

from ..control.drive import Drive, command_for
from ..control.mujoco_base import MujocoBase
from ..planning.costmap import astar_costmap
from ..world.apartment import Apartment
from .policy import CHECKPOINT, WaypointPolicy

ROUTES = (
    ((5, 3), (14, 4)),  # through the kitchen door
    ((14, 4), (4, 3)),  # back to the living room
    ((5, 3), (5, 11)),  # into the bedroom
    ((5, 3), (18, 11)),  # two doors
)


def benchmark(actor: Path, trials: int, seed: int) -> dict:
    if trials < 1:
        raise ValueError("Need at least one trial")
    rng = random.Random(seed)
    home = Apartment()
    policies = {"classic": command_for, "ppo": WaypointPolicy(actor)}
    runs = []
    for i in range(trials):
        start, goal = ROUTES[i % len(ROUTES)]
        yaw = rng.uniform(-math.pi, math.pi)
        path = astar_costmap(home, start, goal).path

        def orient(root, angle=yaw):
            root.find("worldbody/body[@name='base']").set(
                "quat", f"{math.cos(angle / 2)} 0 0 {math.sin(angle / 2)}"
            )

        for name, policy in policies.items():
            base = MujocoBase(home, start, setup_scene=orient)
            result = Drive(base, policy=policy).follow(path)
            runs.append(
                {
                    "trial": i,
                    "policy": name,
                    "start": start,
                    "goal": goal,
                    "yaw": yaw,
                    "status": result.status,
                    "steps": result.steps,
                    "elapsed_s": result.elapsed_s,
                    "error_m": result.error_m,
                }
            )
    summary = {}
    for name in policies:
        arrived = [r for r in runs if r["policy"] == name and r["status"] == "arrived"]
        summary[name] = {
            "arrivals": len(arrived),
            "trials": trials,
            "mean_error_m": statistics.mean(r["error_m"] for r in arrived) if arrived else None,
            "mean_time_s": statistics.mean(r["elapsed_s"] for r in arrived) if arrived else None,
        }
    return {"seed": seed, "summary": summary, "runs": runs}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actor", type=Path, default=CHECKPOINT)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--trials", type=int, default=12)
    parser.add_argument("--out", type=Path, default=Path("runs/comparison.json"))
    args = parser.parse_args()
    report = benchmark(args.actor, args.trials, args.seed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))

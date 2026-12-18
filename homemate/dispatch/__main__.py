"""Closed-loop Llama skill selection or a fixed skill in matched MuJoCo rooms."""

from __future__ import annotations

import argparse
import math
import time
from functools import partial
from pathlib import Path

from ..autonomy.mission import dump, run
from ..autonomy.scene import STATIONS
from ..imitation.__main__ import Comparison, TimedPlanner
from ..rgbd.benchmark import setup
from ..team.memory import World
from .manager import LETTERS, Manager, dispatch
from .scenes import GOALS, MODES, REQUESTS, RUNS, trials


class RoutedEpisode(Comparison):
    def __init__(self, *args, skills, **kwargs):
        super().__init__(*args, picker=None, **kwargs)
        self.skills = skills

    def supervisor(self, state):
        result = super().supervisor(state)
        if result["scores"]:
            self.report["navigation_hits"].append(self.policy.nav_hit)
        return result

    select_skill = staticmethod(dispatch)

    def execute(self, tool, task):
        if tool != "grasp":
            return super().execute(tool, task)
        # TeamEpisode has checked the one-shot permit, current target and stationary base.
        choice = self.select_skill(
            self.report["controller"],
            self.policy,
            task.goal,
            self.scans[-1],
            self.detector.rgb,
        )
        self.report["dispatches"].append(choice)
        self.picker = self.skills[choice["selected"]]
        try:
            return super().execute(tool, task)
        finally:
            self.picker = None


def episode(
    name,
    case,
    intent,
    mode,
    folder,
    planner,
    supervisor,
    camera,
    skills,
    episode_class=RoutedEpisode,
):
    if (folder / "world.sqlite").exists():
        raise FileExistsError(f"Use a new --out. Existing trial: {folder}")
    goal = GOALS[intent]
    detail = {
        "controller": mode,
        "head": "llama",
        "threads": 1,
        "inferences": [],
        "dispatches": [],
        "navigation_hits": [],
    }
    memory = World(folder / "world.sqlite", goal)
    factory = partial(
        episode_class, mode="D", world=memory, report=detail, skills=skills
    )
    start = time.perf_counter()
    try:
        r = run(
            name,
            folder,
            planner,
            None,
            supervisor,
            goal,
            case=case,
            detector=camera,
            episode_factory=factory,
        )
    finally:
        memory.close()
    detail["wall_s"] = time.perf_counter() - start
    r["team"] = detail
    # Truth is used only to score localization after the robot has stopped.
    x, y = STATIONS[case.mug][1]
    r["localization_errors_m"] = [
        math.dist(f["pose"]["xy"], (x + case.offset, y + case.depth_offset))
        for f in r["perception"]
        if f["pose"] and f["target"] == case.mug
    ]
    dump(folder / "result.json", r)
    print(
        "RESULT",
        mode,
        name,
        r["status"],
        [s["selected"] for s in detail["dispatches"]],
        round(detail["wall_s"], 2),
        flush=True,
    )


def main(
    *,
    manager_class=Manager,
    episode_class=RoutedEpisode,
    output=RUNS,
    cases=None,
    description=__doc__,
):
    cases = trials() if cases is None else cases
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--mode", choices=[*MODES, "all"], default="auto")
    parser.add_argument(
        "--layout",
        choices=[*dict.fromkeys(n.split("-")[0] for n in cases), "all"],
        default="market",
    )
    parser.add_argument("--request", choices=[*REQUESTS, "all"], default="express")
    parser.add_argument("--out", type=Path, default=output)
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--shards", type=int, default=1)
    args = parser.parse_args()
    if not 0 <= args.shard < args.shards:
        parser.error("Expected 0 <= shard < shards")
    root = args.out / args.mode
    setup(root)
    import torch

    from ..imitation.learning import Picker
    from ..manipulation.planner import Planner
    from ..team.navigation import navfn
    from ..team.perception import Sensors

    class Camera(Sensors):
        def detect(self, rgb, *args):
            self.rgb = rgb.copy()
            return super().detect(rgb, *args)

    torch.set_num_threads(1)
    navfn()
    camera = Camera()
    skills = {p: Picker(p) for p in LETTERS if args.mode in ("all", "auto", p)}
    supervisor = manager_class()
    planner = TimedPlanner(Planner())
    try:
        for i, (name, (case, intent)) in enumerate(cases.items()):
            if (i // len(REQUESTS)) % args.shards != args.shard:
                continue
            if args.layout not in ("all", name.split("-")[0]) or args.request not in (
                "all",
                intent,
            ):
                continue
            shift = i % len(MODES)
            modes = (
                MODES[shift:] + MODES[:shift] if args.mode == "all" else (args.mode,)
            )
            for mode in modes:
                episode(
                    name,
                    case,
                    intent,
                    mode,
                    args.out / mode / name,
                    planner,
                    supervisor,
                    camera,
                    skills,
                    episode_class,
                )
    finally:
        planner.close()
        supervisor.close()


if __name__ == "__main__":
    main()

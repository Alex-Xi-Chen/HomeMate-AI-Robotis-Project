"""Six combinations, each starting from empty search memory in a private ROS namespace."""

from __future__ import annotations

import argparse
import time
from functools import partial
from pathlib import Path

from ..autonomy.mission import dump, run
from ..rgbd.benchmark import setup
from ..team.memory import World
from ..team.runtime import TeamEpisode
from .protocol import GOAL, HEADS, OUT, POLICIES, tests


class TimedPlanner:
    def __init__(self, planner):
        self.base = planner
        self.parts = []

    def __getattr__(self, name):
        return getattr(self.base, name)

    def measure(self, name, *args):
        start = time.perf_counter()
        try:
            return getattr(self.base, name)(*args)
        finally:
            self.parts.append([name, 1000 * (time.perf_counter() - start)])

    def plan(self, *args):
        return self.measure("plan", *args)

    def solve(self, *args):
        return self.measure("solve", *args)


class Comparison(TeamEpisode):
    radial = False

    def __init__(self, *args, picker, **kwargs):
        super().__init__(*args, **kwargs)
        self.picker = picker

    def execute(self, tool, task):
        if tool != "grasp":
            return super().execute(tool, task)
        frame = self.scans[-1]
        state = self.arm.topics.read()
        planner = self.arm.planner
        planner.parts.clear()
        log = {
            "scan": frame["scan"],
            "joints": state.tolist(),
            "first_segment": len(self.arm.plans),
        }
        self.report["inferences"].append(log)
        try:
            if self.picker is not None:
                from .motion import Motion

                start = time.perf_counter()
                prediction = self.picker.predict(self.detector.rgb, frame, state)
                log.update(
                    compute_ms=1000 * (time.perf_counter() - start),
                    prediction=prediction.tolist(),
                )
                self.arm.pick_motion = Motion(
                    self.arm, frame, prediction, log, radial=self.radial
                )
            result = super().execute(tool, task)
            log["outcome"] = result["event"]
            return result
        finally:
            self.arm.pick_motion = None
            if self.picker is None:
                log["planner_ms"] = planner.parts.copy()
                log["compute_ms"] = sum(ms for _, ms in planner.parts)
            log["last_segment"] = len(self.arm.plans)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--head", choices=HEADS, default="llama")
    ap.add_argument("--arm", choices=POLICIES, default="smolvla")
    ap.add_argument("--scenario", choices=[*tests(), "all"], default="kitchen")
    ap.add_argument("--out", type=Path, default=OUT / "trials")
    ap.add_argument("--threads", type=int, default=1, choices=(1, 2, 3, 4))
    args = ap.parse_args()
    root = args.out / f"{args.head}-{args.arm}"
    setup(root)
    from ..manipulation.planner import Planner
    from ..team.navigation import navfn
    from ..team.perception import Sensors

    class Camera(Sensors):
        def detect(self, rgb, *args):
            self.rgb = rgb.copy()
            return super().detect(rgb, *args)

    navfn()
    if args.head == "llama":
        from .supervisor import LlamaSupervisor

        supervisor = LlamaSupervisor(args.threads)
    else:
        from ..autonomy.qwen import Qwen

        supervisor = Qwen(threads=args.threads)
    camera = Camera()
    picker = None
    if args.arm != "moveit":
        from .learning import Picker

        picker = Picker(args.arm)
    planner = TimedPlanner(Planner())
    try:
        for name, case in tests().items():
            if args.scenario not in ("all", name):
                continue
            folder = root / name
            if (folder / "world.sqlite").exists():
                ap.error(f"Please use a fresh --out. {folder} already has memory.")
            detail = {
                "controller": args.arm,
                "head": args.head,
                "threads": args.threads,
                "inferences": [],
            }
            memory = World(folder / "world.sqlite", GOAL)
            factory = partial(
                Comparison, mode="D", world=memory, report=detail, picker=picker
            )
            start = time.perf_counter()
            try:
                result = run(
                    name,
                    folder,
                    planner,
                    None,
                    supervisor,
                    GOAL,
                    case=case,
                    detector=camera,
                    episode_factory=factory,
                )
            finally:
                memory.close()
            detail["wall_s"] = time.perf_counter() - start
            result["team"] = detail
            dump(folder / "result.json", result)
            print(
                "RESULT",
                root.name,
                name,
                result["status"],
                detail["choices"],
                len(detail["inferences"]),
                round(detail["wall_s"], 2),
                flush=True,
            )
    finally:
        planner.close()
        if hasattr(supervisor, "close"):
            supervisor.close()


if __name__ == "__main__":
    main()

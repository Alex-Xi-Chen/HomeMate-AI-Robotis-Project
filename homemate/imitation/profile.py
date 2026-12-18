"""Sequential, warmed CPU latency on one fixed set of observations."""

from __future__ import annotations

import gc
import json
import time
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np

from ..autonomy.qwen import Qwen
from ..autonomy.scene import Twin
from ..manipulation.model import HOME
from ..manipulation.planner import Planner
from ..manipulation.servo import CLEARANCE_Z, Servo
from ..rgbd.audit import require
from .archive import pick_input, records
from .assets import sha
from .protocol import GOAL, OUT, PHASES, ROOT, tests
from .supervisor import LlamaSupervisor

REFERENCE = ROOT / "llama-moveit.zip"


def is_delivery(case):
    return case.mug is not None and case.kind == "mug" and case.color == "white"


def summary(values):
    require(
        len(values) > 0 and min(values) > 0 and np.isfinite(values).all(),
        "invalid timing",
    )
    return {
        "median_ms": float(np.median(values)),
        "p95_ms": float(np.percentile(values, 95)),
        "samples_ms": values,
    }


def verify_profile(data):
    names = [k for k, case in tests().items() if is_delivery(case)]
    require(
        data["reference"] == sha(REFERENCE)
        and data["order"] == names + names[::-1]
        and data["threads"] == data["warmups"] == 1,
        "timing protocol",
    )
    for model in ("llama", "qwen", "moveit", "smolvla", "diffusion"):
        item = data[model]
        calls = item["samples_ms"]
        require(
            len(calls) == (10 if model in ("qwen", "llama") else 2 * len(names))
            and all(
                np.isclose(v, item[k])
                for k, v in summary(calls).items()
                if k != "samples_ms"
            ),
            "timing summary",
        )
        if model in ("llama", "qwen"):
            with ZipFile(ROOT / f"{model}-moveit.zip") as z:
                event = json.loads(z.read("side/result.json"))["events"][0]
                require(
                    data["prompt"] == [GOAL, event["context"], event["options"]]
                    and item["choice"] == event["tool"],
                    "timed prompt",
                )


def elapsed(fn, *args):
    start = time.perf_counter_ns()
    res = fn(*args)
    return (time.perf_counter_ns() - start) / 1e6, res


def plan_time(planner, case, frame, rows, plans):
    """Time the same 3 KDL solves and 4 OMPL plans used in live trials."""
    import mujoco as mj

    sim = Twin(case)
    arm = SimpleNamespace(sim=sim, planner=planner)
    p = frame["pose"]
    ms = 0.0
    for phase, plan in zip(PHASES, plans[:4], strict=True):
        require(plan["phase"] == phase, "incomplete reference")
        idx = next(i for i, x in enumerate(rows) if x["phase"] == phase)
        row = rows[idx - 1]
        sim.data.qpos[:] = row["arm"]["qpos"]
        if row["cart"] is not None:
            sim.data.mocap_pos[0] = row["cart"]
        mj.mj_forward(sim.model, sim.data)
        planner.update_scene(sim)
        angles = np.asarray(plan["positions"][0])
        if phase == "stow":
            goal = planner.state(HOME)
        else:
            z = p["xyz"][2] if phase == "descend" else CLEARANCE_Z
            start = time.perf_counter_ns()
            goal = Servo.aim(arm, p["xy"], z, yaw=p["yaw_rad"])
            ms += (time.perf_counter_ns() - start) / 1e6
        duration, traj = elapsed(planner.plan, angles, goal)
        require(len(traj.points) >= 2, "empty plan")
        ms += duration
    return ms


def measure():
    import torch

    from ..rgbd.benchmark import setup
    from .learning import Picker

    torch.set_num_threads(1)
    setup(OUT)
    samples = {}
    with ZipFile(REFERENCE) as z:
        for name, case in tests().items():
            if not is_delivery(case):
                continue
            run, rows, plans = records(z, name)
            inputs = pick_input(z, name, run, run["team"]["inferences"][0])
            samples[name] = (case, inputs, rows, plans)
        choice = json.loads(z.read("side/result.json"))["events"][0]
    task = [GOAL, choice["context"], choice["options"]]
    order = list(samples) + list(reversed(samples))
    result = {
        "reference": sha(REFERENCE),
        "order": order,
        "threads": 1,
        "warmups": 1,
        "prompt": task,
    }

    def save(key, times, **other):
        result[key] = {**summary(times), **other}
        print(key, result[key]["median_ms"], result[key]["p95_ms"], flush=True)

    for name, cls in (("qwen", Qwen), ("llama", LlamaSupervisor)):
        agent = cls(threads=1)
        selected, _ = agent.choose(*task)
        times = []
        for _ in range(10):
            duration, (action, _) = elapsed(agent.choose, *task)
            require(action == selected, "nonrepeatable selection")
            times.append(duration)
        save(name, times, choice=selected)
        if hasattr(agent, "close"):
            agent.close()
        del agent
        gc.collect()
    planner = Planner()
    try:
        times = []
        for key in [order[0], *order]:
            case, inputs, rows, plans = samples[key]
            times.append(plan_time(planner, case, inputs[1], rows, plans))
        save("moveit", times[1:])
    finally:
        planner.close()
    for policy in ("smolvla", "diffusion"):
        gen = Picker(policy)
        gen.predict(*samples[order[0]][1])
        times = []
        for key in order:
            duration, pred = elapsed(gen.predict, *samples[key][1])
            require(
                pred.shape == (4, 7) and np.isfinite(pred).all(), "invalid prediction"
            )
            times.append(duration)
        save(policy, times)
        del gen
        gc.collect()
    verify_profile(result)
    (ROOT / "profile.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    measure()

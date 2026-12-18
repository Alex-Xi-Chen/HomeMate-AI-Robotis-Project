"""Paired physical trials at a parked worktop. No hardware connections."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from ..autonomy.scene import STATIONS, Scenario, Twin
from ..control import Velocity
from ..manipulation import ManipulationError
from .perception import MODES

OUT = Path("runs/rgbd/bench")


def fixtures():
    """15 positives crossing size and orientation, 8 negatives, all paired."""
    cases = {}
    for diameter in (76, 80, 84, 88, 92):
        for index, (angle, offset) in enumerate(
            ((-15, -0.020), (0, 0.016), (15, -0.014))
        ):
            cases[f"mug-{diameter}-{index}"] = Scenario(
                "side",
                diameter_mm=diameter,
                yaw_deg=angle,
                offset=offset,
                clutter=index == 2,
                decoy=False,
            )
    for d in (80, 92):
        for color in ("blue", "red"):
            cases[f"{color}-{d}"] = Scenario(
                "side", color=color, diameter_mm=d, offset=-0.012, decoy=False
            )
        cases[f"can-{d}"] = Scenario("side", kind="can", diameter_mm=d, decoy=False)
    cases["apple"] = Scenario(
        "side", kind="apple", color="red", diameter_mm=98, decoy=False
    )
    cases["empty"] = Scenario(None, decoy=False)
    return cases


def truth(case):
    return case.mug is not None and case.kind == "mug" and case.color == "white"


def save_frame(out, name, state, rgb, depth, xyz, colors):
    # Deterministic image hash asserts the four independent resets really saw the same input.
    digest = hashlib.sha256(
        rgb.tobytes() + depth.tobytes() + xyz.tobytes() + colors.tobytes()
    ).hexdigest()
    folder = out / "inputs"
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / f"{name}.npz"
    if path.exists():
        with np.load(path) as frame:
            if str(frame["sha"]) != digest:
                raise ValueError(
                    "Unpaired trial image. Choose a fresh output directory."
                )
    else:
        tmp = folder / f"{name}-{os.getpid()}.npz"
        np.savez_compressed(
            tmp,
            sha=digest,
            rgb=rgb,
            depth=depth,
            xyz=xyz,
            colors=colors,
            odom=[state.x, state.y, state.yaw],
        )
        tmp.replace(path)
    return digest


def trial(detector, planner, case, name, out, *, trace=None):
    from ..autonomy.arm import Arm
    from ..embodied.ros2 import ros2_simulation
    from .transport import RGBDTopics

    sim = Twin(case, parked=True)
    series = []
    phase = "inspect"

    def set_phase(value):
        nonlocal phase
        phase = value

    def sample(state, cmd):
        if series and state.time_s <= series[-1][0]:
            return
        gap = arm.jaw.feedback()
        reading = arm.telemetry()
        if trace is not None:
            trace.append(sim.data.qpos.copy())
        forces = reading.get("contact_n", {})
        series.append(
            [
                state.time_s,
                phase,
                gap,
                reading.get("cup", [0, 0, 0])[2],
                forces.get("pad_a", 0.0),
                forces.get("pad_b", 0.0),
                forces.get("side_top", 0.0),
                reading.get("tilt_deg", 0.0),
                sim.mcu.drive.report[2],
            ]
        )
        arm.monitor(phase, reading)

    with ros2_simulation(sim) as (base, physics):
        arm = Arm(physics, base, planner, sample, set_phase)
        camera = RGBDTopics(base, physics)
        base.on_step = sample
        state = base.step(Velocity())
        rgb, depth, xyz, colors = camera.read()
        digest = save_frame(out, name, state, rgb, depth, xyz, colors)
        obs = detector.detect(rgb, xyz, colors, state, STATIONS["side"][1])
        pose = obs["pose"]
        outcome = "rejected"
        if pose:
            try:
                result = arm.try_pick(pose["xy"], "side_top", pose=pose)
                outcome = result["event"]
                if outcome == "lifted":
                    set_phase("hold")
                    for _ in range(10):
                        base.step(Velocity())
                    outcome = "held"
            except ManipulationError as exc:
                outcome = str(exc)
    # Scoring uses the known fixture only after control has ended.
    error = yaw_error = diam_error = None
    if pose and truth(case):
        x, y = STATIONS["side"][1]
        error = math.dist(pose["xy"], (x + case.offset, y)) * 1000
        yaw_error = abs(math.degrees(pose.get("yaw_rad") or 0.0) - case.yaw_deg)
        diam_error = abs(pose["diameter_mm"] - case.diameter_mm)
    return {
        "id": name,
        "mode": detector.mode,
        "fixture": asdict(case),
        "target": truth(case),
        "observation": obs,
        "input_sha256": digest,
        "outcome": outcome,
        "center_error_mm": error,
        "yaw_error_deg": yaw_error,
        "diameter_error_mm": diam_error,
        "segments": len(arm.plans),
        "lift_m": arm.metrics.get("lift_m"),
        "mcu": sim.mcu.summary(),
        "ros2": base.counts,
        "series": series,
    }


def setup(out):
    os.environ["ROS_AUTOMATIC_DISCOVERY_RANGE"] = "OFF"
    os.environ.setdefault("MUJOCO_GL", "egl")
    os.environ.setdefault("ROS_LOG_DIR", str(out.resolve() / "ros"))
    if (Path(sys.prefix) / "share/ament_index").exists():
        os.environ.setdefault("AMENT_PREFIX_PATH", sys.prefix)


def benchmark(out, modes, variant, weights=None):
    from ..manipulation.planner import Planner
    from .perception import Detector

    planner = Planner()
    try:
        for mode in modes:
            detector = Detector(mode, variant=variant, weights=weights)
            folder = out / mode
            folder.mkdir(exist_ok=True, parents=True)
            for name, case in fixtures().items():
                row = trial(detector, planner, case, name, out)
                (folder / f"{name}.json").write_text(
                    json.dumps(row, allow_nan=False) + "\n"
                )
                print(mode, name, row["outcome"], row["center_error_mm"], flush=True)
    finally:
        planner.close()


def latency(out, variant, repeats, weights=None):
    # Run in a separate, otherwise idle process. Model loading and transport excluded.
    import time

    from .cloud import project
    from .perception import Detector

    entries = []
    models = {m: Detector(m, variant=variant, weights=weights) for m in MODES}
    for name in fixtures():
        with np.load(out / "inputs" / f"{name}.npz") as f:
            rgb, depth, xyz, colors = (f[k] for k in ("rgb", "depth", "xyz", "colors"))
            x, y, yaw = f["odom"]
        odom = SimpleNamespace(x=x, y=y, yaw=yaw)
        for i in range(repeats + 1):
            start = time.perf_counter()
            project(rgb, depth)
            ms = (time.perf_counter() - start) * 1000
            for m, detector in models.items():
                obs = detector.detect(rgb, xyz, colors, odom, STATIONS["side"][1])
                if i:
                    entries.append(
                        {
                            "id": name,
                            "mode": m,
                            "repeat": i,
                            "accepted": obs["ok"],
                            "project_ms": ms if m != "mono" else 0.0,
                            "detect_ms": obs["latency_ms"],
                        }
                    )
    (out / "latency.json").write_text(json.dumps(entries, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--mode", choices=[*MODES, "all", "latency"], default="all")
    p.add_argument(
        "--weights", type=Path, help="Directory of trained PointNet++ .npz files"
    )
    p.add_argument("--variant", choices=["msg", "ssg"], default="msg")
    args = p.parse_args()
    setup(args.out)
    if args.mode == "latency":
        latency(args.out, args.variant, 3, args.weights)
    else:
        benchmark(
            args.out,
            MODES if args.mode == "all" else [args.mode],
            args.variant,
            args.weights,
        )

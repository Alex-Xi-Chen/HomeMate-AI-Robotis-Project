"""Collect independent RGB-D demonstrations from MoveIt in a parked MuJoCo twin."""

from __future__ import annotations

import argparse
import math
from dataclasses import asdict
from zipfile import ZIP_DEFLATED, ZipFile

from ..autonomy.arm import Arm
from ..autonomy.mission import dump
from ..autonomy.scene import STATIONS, Twin
from ..control import Velocity
from ..manipulation import ManipulationError
from ..rgbd.benchmark import setup
from ..team.inputs import archive_frame
from .protocol import OUT, SEEDS, designs


def teach(key, case, dock, view, sensor, planner, folder):
    import mujoco

    from ..embodied.ros2 import ros2_simulation
    from ..rgbd.transport import RGBDTopics

    sim = Twin(case, parked=True)
    # Vary the spawn pose only at reset, before the controller starts.
    sim.data.qpos[:2] += dock[:2]
    a = (-math.pi / 2 + dock[2]) / 2
    sim.data.qpos[3:7] = [math.cos(a), 0, 0, math.sin(a)]
    mujoco.mj_forward(sim.model, sim.data)
    rows = []
    phase = "observe"

    def set_phase(s):
        nonlocal phase
        phase = s

    def sample(state, cmd):
        if rows and state.time_s <= rows[-1][0]:
            return
        gap = arm.jaw.feedback()
        reading = arm.telemetry()
        f = reading["contact_n"]
        rows.append(
            [
                state.time_s,
                phase,
                gap,
                reading["cup"][2],
                f.get("pad_a", 0.0),
                f.get("pad_b", 0.0),
                f.get("side_top", 0.0),
                reading["tilt_deg"],
                sim.mcu.drive.report[2],
                reading["qpos"],
            ]
        )
        arm.monitor(phase, reading)

    with ros2_simulation(sim) as (base, physics):
        arm = Arm(physics, base, planner, sample, set_phase)
        cam = RGBDTopics(base, physics)
        base.on_step = sample
        state = base.step(Velocity())
        sensor.camera = view
        rgb, depth, xyz, colors = cam.read(camera=view)
        frame = sensor.detect(rgb, xyz, colors, state, STATIONS["side"][1])
        frame.update(target="side", cloud_points=len(xyz))
        with ZipFile(folder / (key + ".zip"), "w", compression=ZIP_DEFLATED) as z:
            archive_frame(z, key, frame, rgb, depth, xyz, colors)
        q = arm.topics.read().tolist()
        pose = frame["pose"]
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
            except ManipulationError as e:
                outcome = str(e)
    data = {
        "id": key,
        "case": asdict(case),
        "spawn": dock,
        "frame": frame,
        "joints": q,
        "outcome": outcome,
        "series": rows,
        "plans": arm.plans,
        "mcu": sim.mcu.summary(),
        "ros": base.counts,
    }
    dump(folder / (key + ".json"), data)
    print(key, view, outcome, len(rows), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--shards", type=int, default=1)
    args = parser.parse_args()
    if not 0 <= args.shard < args.shards:
        parser.error("shard is outside the configured range")
    folder = OUT / "expert"
    folder.mkdir(parents=True, exist_ok=True)
    setup(folder)
    from ..manipulation.planner import Planner
    from ..team.perception import Sensors

    planner = Planner()
    try:
        sensor = Sensors()
        for split in SEEDS:
            for i, record in enumerate(designs(split)):
                if i % args.shards == args.shard:
                    teach(*record, sensor, planner, folder)
    finally:
        planner.close()


if __name__ == "__main__":
    main()

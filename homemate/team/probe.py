"""Additional paired stationary perception check. No actions or grasp outcomes."""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from ..ablation.protocol import CONDITIONS
from ..autonomy.scene import STATIONS, Twin
from ..control import Velocity
from ..cross.protocol import valid_observation
from ..rgbd.audit import require
from .agents import reflection, review_need
from .inputs import archive_frame, check_frame
from .scenes import Room

SEED = 609251
REPORT = Path("docs/team")


def layouts():
    rng = random.Random(SEED)
    for condition in CONDITIONS:
        for style in range(4):
            params = {
                "condition": condition,
                "style": style,
                "occlusion": rng.uniform(0.15, 0.9),
                "offset": rng.uniform(-0.013, 0.017),
                "yaw_deg": rng.uniform(-21, 15),
                "diameter_mm": rng.uniform(79, 92),
                "handle_scale": rng.uniform(0.5, 0.73),
            }
            for kind in ("mug", "can"):
                yield (
                    f"{condition}-{style}-{kind}",
                    Room("side", kind=kind, decoy=False, **params),
                )


def acquire(z, sensor):
    import mujoco as mj

    from ..embodied.ros2 import ros2_simulation
    from ..rgbd.cloud import capture, project

    for name, case in layouts():
        sim = Twin(case, parked=True)
        frames = []
        with (
            ros2_simulation(sim) as (base, _),
            mj.Renderer(sim.model, width=448, height=448) as renderer,
        ):
            state = base.step(Velocity())
            for view in ("front_rgb", "review_rgb"):
                sensor.camera = view
                rgb, depth = capture(sim, renderer, camera=view)
                xyz, colors = project(rgb, depth)
                frame = sensor.detect(rgb, xyz, colors, state, STATIONS["side"][1])
                frame.update(target="side", cloud_points=len(xyz))
                archive_frame(z, name + "-" + view, frame, rgb, depth, xyz, colors)
                frames.append(frame)
                if not review_need(frame):
                    break
        z.writestr(
            name + ".json",
            json.dumps({"fixture": asdict(case), "frames": frames}, allow_nan=False),
        )
        print(name, [round(f["scores"]["mug"], 3) for f in frames], flush=True)


def verify(z, detector=None):
    trials = []
    for name, case in layouts():
        data = json.loads(z.read(name + ".json"))
        require(data["fixture"] == asdict(case), name)
        frames = data["frames"]
        first = frames[0]
        reason = review_need(first)
        views = ["front_rgb"] + (["review_rgb"] if reason else [])
        for f, view in zip(frames, views, strict=True):
            require(
                valid_observation(f)
                and f["view"] == view
                and f["odom"] == first["odom"],
                name,
            )
            check_frame(z, name + "-" + view, f, detector)
        decision = first["ok"]
        if reason:
            last = frames[-1]
            legal = {"grasp": "grasp"} if last["ok"] else {}
            response = reflection(
                {
                    "frame": last,
                    "hints": [],
                    "options": legal,
                    "legal": legal,
                    "anchor": first["pose"]["xy"] if first["ok"] else None,
                }
            )
            decision = "grasp" in response["options"]
        trials.append(
            {
                "name": name,
                "kind": case.kind,
                "front": first["ok"],
                "review": decision,
                "trigger": reason,
                "before": first["scores"]["mug"],
                "after": frames[-1]["scores"]["mug"],
            }
        )
    return {
        "seed": SEED,
        "reviewed": sum(bool(t["trigger"]) for t in trials),
        "accepted": {
            k: {
                m: sum(t[m] for t in trials if t["kind"] == k)
                for m in ("front", "review")
            }
            for k in ("mug", "can")
        },
        "trials": trials,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=REPORT)
    ap.add_argument("--capture", action="store_true")
    ap.add_argument("--infer", action="store_true")
    args = ap.parse_args()
    sensor = None
    if args.capture or args.infer:
        from ..rgbd.benchmark import setup
        from .perception import Sensors

        setup(args.out)
        sensor = Sensors()
    args.out.mkdir(parents=True, exist_ok=True)
    source = args.out / "probe.zip"
    if args.capture:
        with ZipFile(source, "w", compression=ZIP_DEFLATED) as z:
            acquire(z, sensor)
    with ZipFile(source) as z:
        result = verify(z, sensor if args.infer else None)
    p = args.out / "probe.json"
    if args.capture:
        p.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    require(json.loads(p.read_text()) == result, "Probe report mismatch")
    print(result["accepted"], "rechecked", result["reviewed"])


if __name__ == "__main__":
    main()

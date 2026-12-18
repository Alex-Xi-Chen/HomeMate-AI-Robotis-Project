"""Render physical qpos traces, synchronized at manipulation phase boundaries."""

from __future__ import annotations

import hashlib
import json
from zipfile import ZipFile

import numpy as np
from PIL import Image

from ..ablation.panels import page
from ..autonomy.scene import Twin
from ..manipulation.replay import BLUE, GOLD, GREEN, PANEL, SOFT, TEXT
from .protocol import OUT, POLICIES, ROOT, tests

MOVIE = OUT / "frames"
TITLES = ("MoveIt 2", "SmolVLA", "Diffusion Policy")
COLORS = (BLUE, GREEN, GOLD)
PHASES = [
    ("approach", "从停车位伸向杯子", 36),
    ("descend", "张开夹爪，下降到杯身两侧", 30),
    ("close", "闭合夹指，观察间距和接触力", 49),
    ("lift", "靠双指摩擦力抬起杯子", 35),
    ("stow", "抓稳后将杯子收到底盘上方", 39),
    ("carry", "保持双指夹持，驶向客厅", 98),
    ("turn_to_table", "底盘停稳，转向客厅桌面", 21),
    ("extend", "伸向放置点", 25),
    ("lower", "把杯子放到桌面上", 25),
    ("release", "松开双指，检查桌面对杯子的支撑", 40),
    ("withdraw", "撤离夹爪", 20),
    ("home", "机械臂回到初始姿态", 23),
    ("settle", "检查杯子能否独立站稳", 17),
]


def trace(policy, live):
    name = "llama-" + policy
    key = "kitchen/trace.jsonl"
    if live:
        raw = (OUT / "trials" / name / key).read_bytes()
    else:
        with ZipFile(ROOT / (name + ".zip")) as z:
            raw = z.read(key)
    rows = [json.loads(line) for line in raw.splitlines()]
    return hashlib.sha256(raw).hexdigest(), {
        p: [r for r in rows if r["phase"] == p] for p, *_ in PHASES
    }


def viewpoint(cam, row, fraction):
    phase = row["phase"]
    if phase == "carry":
        cam.lookat[:] = (row["x"], row["y"], 0.26)
        cam.azimuth, cam.elevation, cam.distance = 116, -58, 2.95
        return
    wide = {
        "approach": 1 - fraction,
        "stow": fraction,
        "turn_to_table": 1.0,
        "extend": 1 - fraction,
        "home": fraction,
        "settle": 1.0,
    }.get(phase, 0.0)
    cam.azimuth = (
        316 if phase in ("approach", "descend", "close", "lift", "stow") else 219
    )
    cam.elevation = -19 - 5 * wide
    cam.distance = 0.54 + 0.84 * wide
    cam.lookat[:] = np.array(row["arm"]["cup"]) + [0, 0.008 + 0.115 * wide, 0.055]


def render(live):
    import mujoco as mj

    MOVIE.mkdir(parents=True, exist_ok=True)
    hashes, groups = zip(*(trace(p, live) for p in POLICIES), strict=True)
    sim = Twin(tests()["kitchen"])
    model = sim.model
    model.vis.quality.shadowsize = 1024
    model.vis.quality.offsamples = 2
    cam = mj.MjvCamera()
    opt = mj.MjvOption()
    opt.flags[mj.mjtVisFlag.mjVIS_RANGEFINDER] = False
    index = []
    with mj.Renderer(model, width=384, height=260) as renderer:
        for phase, heading, n in PHASES:
            print(phase, len(index), flush=True)
            for i in range(n):
                f = i / (n - 1)
                frame, d, t = page(
                    "厨房取杯    /    Llama 主管",
                    heading,
                    "按动作阶段对齐回放，右上角为各自的仿真时间。运送和放置共用控制器。",
                )
                times = []
                for col, g in enumerate(groups):
                    row = g[phase][round(f * (len(g[phase]) - 1))]
                    times.append(row["time_s"])
                    sim.data.qpos[:] = row["arm"]["qpos"]
                    mj.mj_forward(model, sim.data)
                    viewpoint(cam, row, f)
                    renderer.update_scene(sim.data, camera=cam, scene_option=opt)
                    x = 48 + col * 400
                    d.rounded_rectangle((x, 188, x + 384, 601), 11, PANEL)
                    t(x + 15, 216, TITLES[col], 23, COLORS[col], True)
                    t(x + 369, 216, f"{row['time_s']:.2f} s", 20, SOFT, False, "rm")
                    frame.paste(Image.fromarray(renderer.render()), (x, 243))
                    h = row["h743"]
                    force = row["arm"]["contact_n"]
                    a, b = (force.get("pad_" + s, 0) for s in "ab")
                    t(x + 15, 530, "夹爪间距", 19, SOFT)
                    t(x + 369, 530, f"{h['gap_mm']:.2f} mm", 21, TEXT, True, "rm")
                    t(x + 15, 572, "左右指接触力", 19, SOFT)
                    t(
                        x + 369,
                        572,
                        f"{a:.1f}  /  {b:.1f} N",
                        21,
                        GREEN if min(a, b) >= 1 else TEXT,
                        True,
                        "rm",
                    )
                frame.save(MOVIE / f"{len(index):04d}.png", compress_level=1)
                index.append([phase, times])
    (MOVIE / "index.json").write_text(json.dumps({"sha": hashes, "frames": index}))


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--live", action="store_true", help="Use local trial logs before archiving"
    )
    render(ap.parse_args().live)

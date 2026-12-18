"""Render the physical base, jaw and object trajectories from two automatic trials."""

from __future__ import annotations

import argparse
import hashlib
import json
from zipfile import ZipFile

import numpy as np
from PIL import Image

from ..ablation.panels import page
from ..autonomy.scene import Twin
from ..manipulation.replay import BLUE, GOLD, GREEN, LINE, PANEL, SOFT, TEXT
from ..rgbd.audit import require
from .scenes import OUT, ROOT, RUNS, layouts

FRAMES = OUT / "frames"
SKILLS = {"diffusion": "Diffusion Policy", "smolvla": "SmolVLA"}
COLORS = {"diffusion": BLUE, "smolvla": GREEN}
PICK = (
    ("approach", "接近杯子"),
    ("descend", "张开夹爪，下探到杯身两侧"),
    ("close", "双指闭合"),
    ("lift", "抬起白杯"),
    ("stow", "保持夹持，收回机械臂"),
)
DROP = (
    ("carry", "保持双侧接触，绕开推车返回客厅"),
    ("turn_to_table", "转向客厅桌面"),
    ("extend", "伸臂对准放置点"),
    ("lower", "将白杯放到桌上"),
    ("release", "松开夹爪，检查桌面支撑"),
    ("withdraw", "撤离夹爪"),
    ("home", "收回机械臂"),
    ("settle", "确认杯子独立站稳"),
)


def inputs(key, live=False):
    files = (f"{key}/trace.jsonl", f"{key}/result.json")
    if live:
        data = [(RUNS / "auto" / path).read_bytes() for path in files]
    else:
        with ZipFile(ROOT / "auto.zip") as z:
            data = [z.read(path) for path in files]
    r = json.loads(data[1])
    require(
        r["delivered"] and r["team"]["controller"] == "auto",
        "requires completed automatic trial",
    )
    return (
        r,
        [json.loads(s) for s in data[0].splitlines()],
        hashlib.sha256(b"".join(data)).hexdigest(),
    )


def pose(cam, row, fraction):
    phase = row["phase"]
    if phase in ("travel", "brake", "align", "carry"):
        cam.lookat[:] = (row["x"] + 0.27, row["y"], 0.21)
        cam.azimuth, cam.elevation, cam.distance = 103, -63, 2.75
        return
    wide = {
        "approach": 1 - fraction,
        "stow": fraction,
        "turn_to_table": 1.0,
        "extend": 1 - fraction,
        "home": fraction,
        "settle": 1.0,
    }.get(phase, 0.0)
    cam.azimuth = 312 if phase in dict(PICK) else 219
    cam.elevation = -21 - 7 * wide
    cam.distance = 0.615 + 0.79 * wide
    cam.lookat[:] = np.array(row["arm"]["cup"]) + [0, 0.01 + 0.12 * wide, 0.055]


def overlay(rgb, row, r, head, section):
    nav = section == "detour"
    label = "边桌单杯" if section == "clear" else "厨房混放"
    skill = r["team"]["dispatches"][0]["selected"]
    title = "导航与避障" if nav else SKILLS[skill]
    accent = GOLD if nav else COLORS[skill]
    caption = (
        "推车进入原定路线，激光测距触发停车。底盘更新路径，继续前往厨房。"
        if nav
        else "根据实测关节角执行预测轨迹，夹爪和轮子使用 STM32H743 软件在环反馈。"
    )
    img, d, t = page(f"加急配送    /    {label}", head, caption)
    img.paste(rgb, (48, 193))
    d.rounded_rectangle((814, 193, 1232, 607), 14, PANEL)
    t(838, 232, title, 28, accent, True)
    t(1208, 232, "仿真回放", 18, SOFT, False, "rm")
    d.line((838, 269, 1208, 269), fill=LINE, width=2)
    if nav:
        details = [
            ("仿真时间", f"{row['time_s']:.2f} s"),
            ("前向测距", f"{row['front_m']:.3f} m"),
            ("底盘线速度", f"{row['cmd_vel']['linear']:.2f} m/s"),
            ("底盘位置 X", f"{row['x']:.2f} m"),
            (
                "路径状态",
                "重新规划"
                if row["step"] == 4
                else ("遇阻停车" if row["phase"] == "brake" else "按原路径行进"),
            ),
        ]
    else:
        f = row["arm"]["contact_n"]
        a, b = (f.get("pad_" + s, 0) for s in "ab")
        details = [
            ("仿真时间", f"{row['time_s']:.2f} s"),
            ("双指间距", f"{row['h743']['gap_mm']:.2f} mm"),
            ("左右指接触力", f"{a:.1f} / {b:.1f} N"),
            ("杯心高度", f"{row['arm']['cup'][2] * 1000:.1f} mm"),
            ("杯身倾角", f"{row['arm']['tilt_deg']:.2f}°"),
        ]
    for i, (k, v) in enumerate(details):
        t(838, 304 + 53 * i, k, 20, SOFT)
        t(1208, 304 + 53 * i, v, 21, TEXT, True, "rm")
    d.line((838, 552, 1208, 552), fill=LINE, width=1)
    t(838, 578, "按动作分段加速", 18, SOFT)
    t(1208, 578, "MuJoCo", 19, accent, True, "rm")
    return img


def schedule(key, rows):
    if key == "market":
        for step, phase, n, title in [
            (3, "travel", 30, "推车驶入前方通道"),
            (3, "brake", 16, "激光测到障碍，停车"),
            (4, "travel", 72, "绕过推车，继续前往厨房"),
            (4, "align", 10, "底盘停靠，准备复核"),
        ]:
            yield (
                "detour",
                title,
                [r for r in rows if r["step"] == step and r["phase"] == phase],
                n,
            )
    phases = PICK if key == "clear" else PICK + DROP
    counts = (
        (30, 26, 36, 29, 29)
        if key == "clear"
        else (30, 25, 38, 29, 30, 86, 20, 20, 20, 32, 15, 16, 9)
    )
    for (phase, title), n in zip(phases, counts, strict=True):
        yield key, title, [r for r in rows if r["phase"] == phase], n


def render(live=False):
    import mujoco as mj

    FRAMES.mkdir(parents=True, exist_ok=True)
    index = {"sources": {}, "frames": []}
    for key in ("clear", "market"):
        name = key + "-express"
        run, rows, digest = inputs(name, live)
        index["sources"][name] = digest
        sim = Twin(layouts()[key])
        m = sim.model
        m.vis.quality.shadowsize = 1024
        m.vis.quality.offsamples = 2
        cam = mj.MjvCamera()
        opt = mj.MjvOption()
        opt.flags[mj.mjtVisFlag.mjVIS_RANGEFINDER] = False
        with mj.Renderer(m, width=744, height=414) as renderer:
            for section, heading, group, n in schedule(key, rows):
                print(section, group[0]["phase"], len(index["frames"]), flush=True)
                for i in range(n):
                    frac = i / (n - 1)
                    row = group[round(frac * (len(group) - 1))]
                    sim.data.qpos[:] = row["arm"]["qpos"]
                    if row["cart"] is not None:
                        sim.data.mocap_pos[0] = row["cart"]
                    mj.mj_forward(m, sim.data)
                    pose(cam, row, frac)
                    renderer.update_scene(sim.data, camera=cam, scene_option=opt)
                    img = overlay(
                        Image.fromarray(renderer.render()), row, run, heading, section
                    )
                    img.save(
                        FRAMES / f"{len(index['frames']):04d}.png", compress_level=1
                    )
                    index["frames"].append([section, row["phase"], row["time_s"]])
    (FRAMES / "index.json").write_text(json.dumps(index))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--live", action="store_true", help="Render from uncompressed trial files"
    )
    render(ap.parse_args().live)

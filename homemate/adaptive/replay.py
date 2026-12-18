"""Re-render a completed rear delivery from measured states, without pose interpolation."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from zipfile import ZipFile

from PIL import Image

from ..ablation.panels import page
from ..autonomy.scene import Twin
from ..dispatch.replay import COLORS, SKILLS, pose
from ..dispatch.scenes import layouts
from ..manipulation.replay import GOLD, LINE, PANEL, SOFT, TEXT
from ..rgbd.audit import require
from .scenes import OUT, ROOT

KEY = "back-express"
FRAMES = OUT / "frames"
STAGES = [
    ("fine_dock", "底盘低速靠近，停稳后复核", 48),
    ("approach", "复核通过，机械臂接近白杯", 44),
    ("descend", "在后挡板前下探到杯身两侧", 40),
    ("close", "等待双指夹稳杯身", 48),
    ("lift", "双指夹紧，抬升白杯", 42),
    ("stow", "收臂，保持两侧夹持", 32),
    ("carry", "将白杯送回客厅", 76),
    ("turn_to_table", "转向客厅桌面", 20),
    ("extend", "伸臂对准放置点", 24),
    ("lower", "放到桌面上", 24),
    ("release", "松开两指，让桌面支撑杯子", 30),
    ("withdraw", "夹爪离开杯身", 16),
    ("home", "收回机械臂", 24),
    ("settle", "白杯已独立站稳", 12),
]


def inputs(live=False):
    files = [f"{KEY}/{k}" for k in ("result.json", "trace.jsonl")]
    if live:
        data = [(OUT / "new" / "auto" / k).read_bytes() for k in files]
    else:
        with ZipFile(ROOT / "after" / "auto.zip") as z:
            data = [z.read(k) for k in files]
    r = json.loads(data[0])
    require(
        r["delivered"]
        and r["team"]["check_reach"]
        and r["team"]["inferences"][0]["radial"],
        "rear replay",
    )
    return (
        r,
        [json.loads(s) for s in data[1].splitlines()],
        hashlib.sha256(b"".join(data)).hexdigest(),
    )


def overlay(rgb, r, row, title):
    phase = row["phase"]
    docking = phase == "fine_dock"
    skill = r["team"]["dispatches"][0]["selected"]
    accent = GOLD if docking else COLORS[skill]
    if docking:
        text = "底盘根据里程计和激光测距前进。旧目标已清除，停稳后再用第二视角测量。"
    elif phase in ("approach", "descend", "close", "lift", "stow"):
        text = "下探与抬升时，腕部中心在机械臂的径向平面内沿直线运动。每段轨迹先做碰撞和间隙检查。"
    else:
        text = "导航与放置沿用公共控制流程。记录来自 MuJoCo 及 STM32H743 软件在环，每段按比例回放。"
    img, d, t = page("厨房台面后沿    /    加急配送", title, text)
    img.paste(rgb, (48, 193))
    d.rounded_rectangle((814, 193, 1232, 607), 14, PANEL)
    t(838, 232, "停靠控制" if docking else "抓取技能", 20, SOFT)
    t(1208, 232, "H743" if docking else SKILLS[skill], 24, accent, True, "rm")
    d.line((838, 268, 1208, 268), fill=LINE, width=2)
    details = [("仿真时间", f"{row['time_s']:.2f} s")]
    if docking:
        x, y, _ = r["perception"][-2]["odom"]
        details.extend(
            [
                ("底盘前移", f"{1000 * math.hypot(row['x'] - x, row['y'] - y):.1f} mm"),
                ("前向测距", f"{row['front_m'] * 1000:.1f} mm"),
                ("线速度指令", f"{row['cmd_vel']['linear'] * 1000:.0f} mm/s"),
                ("移动上限", "50 mm"),
            ]
        )
    else:
        arm = row["arm"]
        a, b = [arm["contact_n"].get("pad_" + k, 0.0) for k in "ab"]
        details.extend(
            [
                ("双指间距", f"{row['h743']['gap_mm']:.2f} mm"),
                ("双侧接触力", f"{a:.1f} / {b:.1f} N"),
                ("杯心高度", f"{arm['cup'][2] * 1000:.1f} mm"),
                ("杯身倾角", f"{arm['tilt_deg']:.2f}°"),
            ]
        )
    for i, (key, value) in enumerate(details):
        t(838, 305 + 53 * i, key, 21, SOFT)
        t(1208, 305 + 53 * i, value, 22, TEXT, True, "rm")
    d.line((838, 551, 1208, 551), fill=LINE, width=1)
    t(838, 580, "仿真轨迹回放", 19, SOFT)
    t(1208, 580, "MuJoCo", 20, accent, True, "rm")
    return img


def render(live=False):
    import mujoco as mj

    FRAMES.mkdir(parents=True, exist_ok=True)
    r, rows, sha = inputs(live)
    sim = Twin(layouts()["back"])
    model = sim.model
    model.vis.quality.shadowsize = 1024
    model.vis.quality.offsamples = 2
    cam = mj.MjvCamera()
    opt = mj.MjvOption()
    opt.flags[mj.mjtVisFlag.mjVIS_RANGEFINDER] = False
    frames = []
    with mj.Renderer(model, height=414, width=744) as renderer:
        for phase, title, count in STAGES:
            print(phase, len(frames), flush=True)
            phase_rows = [s for s in rows if s["phase"] == phase]
            for i in range(count):
                fraction = i / (count - 1)
                row = phase_rows[round((len(phase_rows) - 1) * fraction)]
                sim.data.qpos[:] = row["arm"]["qpos"]
                sim.data.mocap_pos[0] = row["cart"]
                mj.mj_forward(model, sim.data)
                if phase == "fine_dock":
                    cam.lookat[:] = (8.4, -2.68, 0.39)
                    cam.azimuth, cam.elevation, cam.distance = 330, -24, 1.53
                else:
                    pose(cam, row, fraction)
                renderer.update_scene(sim.data, camera=cam, scene_option=opt)
                img = overlay(Image.fromarray(renderer.render()), r, row, title)
                img.save(FRAMES / f"{len(frames):04d}.png", compress_level=1)
                frames.append([phase, row["time_s"]])
    (FRAMES / "index.json").write_text(json.dumps({"source": sha, "frames": frames}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    render(parser.parse_args().live)

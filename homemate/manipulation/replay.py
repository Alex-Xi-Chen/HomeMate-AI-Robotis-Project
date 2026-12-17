"""Render a recorded physical delivery. Requires FFmpeg and Noto Sans CJK."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from functools import lru_cache
from itertools import groupby
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ..world.apartment import Apartment
from .scene import CUP_H, TABLE_Z, build_sim

BG = "#081921"
PANEL = "#112A34"
TEXT = "#F5F7F5"
SOFT = "#AAC1CB"
GREEN = "#60ECC0"
GOLD = "#FFD081"
BLUE = "#88CFFF"
LINE = "#34505B"
# Caption and playback speed in simulation seconds per video second.
PHASE = {
    "navigate_to_device": ("驶向厨房", "PPO 根据位置反馈控制底盘，机械臂保持收拢", 6),
    "brewing": ("停靠", "底盘停稳，等待咖啡机完成模拟冲煮", 6),
    "inspect_cup": ("视觉确认", "CLIP 根据车载相机画面确认杯子", 1),
    "approach": ("规划接近", "MoveIt 2 规划六关节轨迹，夹爪移至杯子上方", 1),
    "descend": ("下降", "夹爪张开，沿杯身两侧下降", 1),
    "close": ("夹紧", "两侧夹指接触杯壁，建立夹持力", 1),
    "lift": ("抬升", "杯子离开台面，夹爪靠摩擦力承重", 1),
    "stow": ("收臂", "保持双侧夹持，将杯子收至底盘上方", 1),
    "deliver_item": ("运送", "穿过厨房门，持续监测两侧夹持力和杯身倾角", 4),
    "turn_to_table": ("对准客厅桌面", "底盘停稳后，机械臂转向放置点", 2),
    "extend": ("伸臂", "将杯子移至目标圆标上方", 1),
    "lower": ("放下", "机械臂下降，杯底靠近桌面", 1),
    "release": ("松开", "夹爪张开，杯子由目标桌面支撑", 1),
    "withdraw": ("撤离", "杯子独立站稳，夹爪向上撤离", 1),
    "home": ("回收", "机械臂回到初始姿态，监测杯子位置", 2),
    "settle": ("递送完成", "确认杯子直立、稳定，夹爪已完全脱离", 1),
}


def camera(cam, row):
    x, y = row["x"], row["y"]
    phase = row["phase"]
    if phase in ("navigate_to_device", "deliver_item"):
        near = math.exp(-(((x - 7.2) / 1.15) ** 2))
        cam.lookat[:] = (x, y, 0.34)
        cam.azimuth = 116
        cam.distance = 1.87 + near * 0.8
        cam.elevation = -31 - 23 * near
    elif phase in ("descend", "close", "lift", "lower", "release", "withdraw"):
        cx, cy, cz = row["arm"]["cup"]
        cam.lookat[:] = (cx, cy, cz + 0.067)
        cam.azimuth = 202
        cam.distance = 0.535
        cam.elevation = -16
    else:
        cam.lookat[:] = (x, y - 0.20, 0.39)
        cam.azimuth = 205
        cam.distance = 1.38
        cam.elevation = -21


@lru_cache(maxsize=32)
def font(size, bold):
    weight = "Bold" if bold else "Regular"
    return ImageFont.truetype(f"/usr/share/fonts/opentype/noto/NotoSansCJK-{weight}.ttc", size, index=2)


def compose(rgb, row, photo, report):
    out = Image.new("RGB", (1280, 720), BG)
    d = ImageDraw.Draw(out)

    def label(x, y, words, size, color=TEXT, bold=False, anchor="lm"):
        d.text((x, y), words, font=font(size, bold), fill=color, anchor=anchor)

    def bar(y, subtitle, value, scale, color):
        label(955, y, subtitle, 18, SOFT)
        label(1227, y, f"{value:.2f} N", 21, color, True, "rm")
        d.rounded_rectangle((956, y + 25, 1227, y + 32), 4, LINE)
        if value > 0.05:
            d.rounded_rectangle((956, y + 25, 956 + 271 * min(value / scale, 1.0), y + 32), 4, color)

    label(29, 37, "HomeMate", 30, GREEN, True)
    label(223, 38, "六轴机械臂   /   咖啡递送", 23, TEXT, True)
    label(1253, 38, "MoveIt 2     +     ROS 2     +     MuJoCo", 19, SOFT, True, "rm")
    out.paste(Image.fromarray(rgb), (26, 79))
    d.rounded_rectangle((930, 79, 1254, 623), 17, PANEL)
    phase = row["phase"]
    title, caption, speed = PHASE[phase]
    arm = row["arm"]
    forces = arm["contact_n"]
    d.rounded_rectangle((46, 98, 227, 143), 10, BG)
    label(62, 119, title, 19, GREEN, True)
    label(212, 119, f"{speed}×", 16, SOFT, True, "rm")
    label(955, 117, "夹爪接触力", 23, TEXT, True)
    bar(176, "夹指 A", forces.get("pad_a", 0), 18, GREEN)
    bar(247, "夹指 B", forces.get("pad_b", 0), 18, GREEN)
    d.line((955, 305, 1227, 305), LINE)
    label(955, 341, "杯子状态", 23, TEXT, True)
    support = forces.get("kitchen_top", 0) + forces.get("delivery_top", 0)
    bar(397, "桌面支撑力", support, 2.0, GOLD)
    height = max(0, arm["cup"][2] - CUP_H - TABLE_Z)
    for y, desc, val in [
        (475, "杯底离台高度", f"{height * 100:.1f} cm"),
        (524, "杯身倾角", f"{arm['tilt_deg']:.2f}°"),
        (577, "仿真时间", f"{row['time_s']:.2f} s"),
    ]:
        label(955, y, desc, 18, SOFT)
        label(1227, y, val, 21, TEXT, True, "rm")
    if phase == "inspect_cup":
        d.rounded_rectangle((48, 176, 358, 553), 12, BG)
        out.paste(photo, (63, 191))
        label(204, 511, "车载 RGB 画面", 19, TEXT, True, "mm")
    d.rounded_rectangle((30, 654, 36, 691), 3, GREEN)
    label(56, 671, caption, 24, TEXT, True)
    note = "仿真回放   /   20 Hz 记录"
    if phase == "settle":
        error = report["manipulation"]["placement"]["error_m"]
        note = f"本次仿真放置误差   {error * 1000:.2f} mm"
    label(1251, 672, note, 18, BLUE, False, "rm")
    return out


def encoder_command(video: Path):
    video.parent.mkdir(parents=True, exist_ok=True)
    return [
        "ffmpeg",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        "1280x720",
        "-r",
        "20",
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-crf",
        "17",
        "-threads",
        "2",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(video),
    ]


def render(folder: Path, video: Path, stills: Path | None = None):
    import mujoco as mj

    report = json.loads((folder / "result.json").read_text())
    if not report.get("manipulation", {}).get("placed") or not report["ok"]:
        raise ValueError("The replay expects a completed physical mug delivery")
    rows = [json.loads(line) for line in (folder / "trace.jsonl").read_text().splitlines()]
    photo = Image.open(folder / "camera.png").resize((280, 280))
    sim = build_sim(Apartment(), "mug")
    cam = mj.MjvCamera()
    mj.mjv_defaultCamera(cam)
    options = mj.MjvOption()
    options.flags[mj.mjtVisFlag.mjVIS_RANGEFINDER] = False
    if stills:
        stills.mkdir(parents=True, exist_ok=True)
    with (
        mj.Renderer(sim.model, width=888, height=544) as renderer,
        subprocess.Popen(encoder_command(video), stdin=subprocess.PIPE) as encoder,
    ):
        for phase, records in groupby(rows, key=lambda r: r["phase"]):
            batch = list(records)[:: PHASE[phase][2]]
            for i, row in enumerate(batch):
                # Visualization only. Reconstruct every joint and free body from the log.
                sim.data.qpos[:] = row["arm"]["qpos"]
                mj.mj_forward(sim.model, sim.data)
                camera(cam, row)
                renderer.update_scene(sim.data, camera=cam, scene_option=options)
                frame = compose(renderer.render(), row, photo, report)
                if stills and i == (len(batch) // 2 if phase == "deliver_item" else len(batch) - 1):
                    frame.save(stills / f"{phase}.png")
                hold = {"inspect_cup": 40, "close": 12, "lift": 14, "release": 14, "settle": 48}
                count = hold.get(phase, 1) if i == len(batch) - 1 else 1
                pixels = frame.tobytes()
                for _ in range(count):
                    encoder.stdin.write(pixels)
    if encoder.returncode:
        raise RuntimeError("FFmpeg could not encode the replay")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--episode", type=Path, default=Path("runs/physical/mug"))
    parser.add_argument("--out", type=Path, default=Path("runs/physical/delivery.mp4"))
    parser.add_argument("--stills", type=Path)
    args = parser.parse_args()
    if sys.platform.startswith("linux") and not os.getenv("DISPLAY"):
        os.environ.setdefault("MUJOCO_GL", "egl")
    render(args.episode, args.out, args.stills)

"""Compose the recorded autonomous delivery with real RGB frames and telemetry."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from contextlib import nullcontext
from itertools import groupby
from pathlib import Path

from PIL import Image, ImageDraw

from ..control.drive import TILE_M
from ..manipulation.replay import (
    BG,
    BLUE,
    GOLD,
    GREEN,
    LINE,
    PANEL,
    SOFT,
    TEXT,
    camera,
    encoder_command,
    font,
)
from ..manipulation.scene import ManipulatorBase, initialize
from ..world.apartment import Apartment
from .scene import Scenario, populate
from .verify import validate

# Phase, caption and temporal subsampling of the 20 Hz trajectory.
PHASES = {
    "start": ("自主取杯", "找到白色咖啡杯，送到客厅桌上", 1),
    "travel": ("自主搜索", "按当前路线前进，持续检查前方测距", 4),
    "align": ("停靠", "车头转向台面，等待相机与里程计同步", 2),
    "brake": ("前方受阻", "推车进入当前路线，底盘减速停车", 1),
    "wait": ("等待通行", "短暂停车后重新测距，检查障碍物是否离开", 1),
    "inspect": ("车载视觉", "对比白杯、苹果和空台面三条描述", 1),
    "approach": ("规划接近", "MoveIt 2 从当前关节位置规划到杯子上方", 2),
    "descend": ("下降", "保持底盘停止，夹指下降到抓取高度", 1),
    "close": ("合拢夹爪", "H743 控制器同步驱动两侧夹指，检查接触力", 4),
    "retreat": ("退出抓取区", "保持夹爪张开，沿原抓取点上方撤离", 1),
    "retract": ("恢复观察姿态", "撤回机械臂，旧的抓取位置已经失效", 2),
    "lift": ("抬升验证", "双指靠摩擦承重，检查杯底离开台面的高度", 1),
    "stow": ("收臂", "保持两侧夹持，将杯子移到底盘上方", 2),
    "carry": ("带杯返回", "沿更新后的路线返回客厅，连续检查夹持力与杯身倾角", 5),
    "turn_to_table": ("转向客厅桌面", "底盘停稳，机械臂转向放置点", 2),
    "extend": ("伸臂", "保持杯子直立，移至目标圆标上方", 2),
    "lower": ("放下", "降低杯底，接近客厅桌面", 1),
    "release": ("松开夹爪", "观察承重从两侧夹指转移到桌面", 4),
    "withdraw": ("撤离", "确认杯子站稳，夹爪向上撤离", 1),
    "home": ("回收机械臂", "检查杯子是否由客厅桌面独立支撑", 2),
    "settle": ("配送完成", "松爪后持续检查杯子的位置、速度、倾角与支撑力", 1),
}
HOLD = {"start": 28, "inspect": 44, "brake": 22, "close": 22, "lift": 18, "settle": 52}
TRAVEL = {"visit_side", "visit_kitchen", "detour", "transport", "wait"}


def view(cam, row):
    phase = row["phase"]
    x, y = row["x"], row["y"]
    if phase in ("start", "travel", "carry", "brake", "wait"):
        if 4.76 <= x <= 6.98 and row["cart"] and phase != "carry":
            cam.lookat[:] = (5.89, -2.27, 0.10)
            cam.azimuth, cam.elevation, cam.distance = 90, -58, 2.85
        else:
            camera(cam, {**row, "phase": "navigate_to_device"})
    elif phase == "settle":
        cam.lookat[:] = (x, y - 0.32, 0.41)
        cam.azimuth, cam.elevation, cam.distance = 202, -19, 1.22
    else:
        camera(cam, row)


def describe(row, event, pick, last):
    phase = row["phase"]
    title, caption, _ = PHASES[phase]
    tool = event["tool"]
    obs = event["observation"]
    if phase == "travel":
        if tool == "detour":
            return "重新规划", "把测到的阻挡格加入地图，用 A* 从当前车位重新选路"
        if tool == "visit_side":
            return title, "先检查较近的边桌，白杯的位置由车载相机确认"
        return title, "继续前往厨房台面，沿途检查前方测距"
    if phase == "inspect":
        if obs["event"] == "rejected":
            return "排除候选台面", "当前图像没有通过白杯检查，继续搜索"
        if pick:
            return "重新定位", "从新图像估计杯身位置，重新生成抓取目标"
        return "找到白杯", "CLIP 确认目标类别，利用杯身轮廓和已知杯径估计位置"
    if tool == "recover" and phase == "release":
        return "抓空恢复", "确认没有负载且杯子仍由桌面支撑，先松开双指"
    if phase in ("approach", "descend", "close"):
        number = pick["index"]
        if phase == "close" and last:
            if obs["event"] == "miss":
                return "抓空", "夹指没有接触杯身，台面仍在承重，取消抬升"
            return "双指接触", "两侧夹指均已建立法向力，允许抬升"
        if pick["injected_offset_m"]:
            return "首次抓取", "测试注入 72 mm 横向偏差，检查机器人能否从抓空中恢复"
        title = f"第 {number} 次抓取 · {title}"
    if phase == "brake":
        return title, f"激光测距 {obs['range_m']:.2f} m，前方路线被占用，停止前进"
    if phase == "settle":
        return title, f"杯子由客厅桌面支撑，水平放置误差 {obs['error_m'] * 1000:.2f} mm"
    return title, caption


def minimap(draw, row, route):
    def point(x, y):
        return (round(958 + (x - 3) * 23), round(208 + (y - 1) * 24))

    for i in range(3, 16):
        for j in range(1, 7):
            cx, cy = point(i, j)
            if i == 12 and j != 3:
                draw.rectangle((cx - 10, cy - 11, cx + 10, cy + 11), LINE)
            else:
                draw.ellipse((cx - 1, cy - 1, cx + 1, cy + 1), LINE)
    for i, j in [(4, 4), (8, 5), (14, 5)]:
        cx, cy = point(i, j)
        draw.rounded_rectangle((cx - 9, cy - 5, cx + 9, cy + 5), 2, BLUE)
    if route:
        path = [point(*cell) for cell in route["path"]]
        draw.line(path, fill=GREEN, width=4, joint="curve")
    if row["cart"]:
        x, y, _ = row["cart"]
        cx, cy = point(x / TILE_M, -y / TILE_M)
        draw.rounded_rectangle((cx - 7, cy - 7, cx + 7, cy + 7), 2, "#FF8B47")
    cx, cy = point(row["x"] / TILE_M, -row["y"] / TILE_M)
    draw.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), TEXT, BG, 2)
    draw.line(
        (cx, cy, cx + 13 * math.cos(row["yaw"]), cy - 13 * math.sin(row["yaw"])),
        TEXT,
        3,
    )


def compose(rgb, row, event, route, pick, photo, last, *, fusion=False, cross=False):
    title, caption = describe(row, event, pick, last)
    if fusion and pick and row["phase"] == "approach" and not pick["injected_offset_m"]:
        caption = f"按新点云调整夹爪至 {pick['gap_mm']:.1f} mm，手腕偏转 {math.degrees(pick['yaw_rad']):+.1f}°"
    out = Image.new("RGB", (1280, 720), BG)
    d = ImageDraw.Draw(out)

    def label(x, y, s, size, fill=TEXT, bold=False, anchor="lm"):
        d.text((x, y), s, font=font(size, bold), anchor=anchor, fill=fill)

    label(26, 36, "HomeMate", 31, GREEN, True)
    label(228, 37, "自主取杯    /    " + title, 25, TEXT, True)
    label(
        1254,
        38,
        "CLIP  ×  PointNet++   /   Cross-Attention Transformer"
        if cross
        else "RGB-D   /   CLIP   +   PointNet++   /   MoveIt 2"
        if fusion
        else "ReAct    +    CLIP    +    ROS 2    +    MoveIt 2",
        19,
        SOFT,
        True,
        "rm",
    )
    out.paste(Image.fromarray(rgb), (26, 79))
    d.rounded_rectangle((930, 79, 1254, 623), 15, PANEL)
    source = "Qwen" if event["logits"] else "规则"
    label(951, 110, f"步骤 {row['step']:02d}    /    {source}", 18, SOFT, True)
    label(1232, 110, f"{row['time_s']:.2f} s", 18, SOFT, True, "rm")
    label(951, 149, event["tool"], 25, GREEN, True)
    d.line((951, 181, 1232, 181), LINE, 1)
    minimap(d, row, route)
    label(976, 357, "客厅", 15, SOFT)
    label(1068, 357, "边桌", 15, SOFT)
    label(1188, 357, "厨房", 15, SOFT)
    d.line((951, 380, 1232, 380), LINE, 1)
    c = row["arm"]["contact_n"]
    h = row["h743"]
    support = sum(
        c.get(name, 0) for name in ["side_top", "kitchen_top", "delivery_top"]
    )
    for index, (name, value, color) in enumerate(
        [
            ("H743 控制周期", f"{h['tick']:,}", TEXT),
            ("夹爪编码器", f"{h['gap_mm']:.1f} mm", BLUE),
            ("夹指 A", f"{c.get('pad_a', 0):.2f} N", GREEN),
            ("夹指 B", f"{c.get('pad_b', 0):.2f} N", GREEN),
            ("桌面支撑", f"{support:.2f} N", GOLD),
        ]
    ):
        y = 410 + index * 45
        label(951, y, name, 19, SOFT)
        label(1232, y, value, 21, color, True, "rm")
    if photo is not None:
        d.rounded_rectangle((45, 100, 365, 480), 12, BG)
        out.paste(photo, (60, 115))
        label(60, 425, "车载 RGB    /    CLIP", 17, SOFT, True)
        label(
            60,
            455,
            f"白杯相对得分    {event['observation']['scores']['mug']:.2%}",
            19,
            GREEN,
            True,
        )
    d.rounded_rectangle((27, 655, 33, 692), 3, GREEN)
    label(50, 671, caption, 23, TEXT, True)
    label(1253, 671, "MuJoCo 变速回放   /   STM32 软件在环", 17, BLUE, False, "rm")
    return out


def render(folder, video, stills, *, comparison=None):
    import mujoco as mj

    report = json.loads((folder / "result.json").read_text())
    if not report["delivered"] or not validate(folder)["passed"]:
        raise ValueError("Expected a validated delivery")
    mode = report["perception"][0].get("mode")
    cross = mode == "cross"
    fusion = cross or mode == "fusion"
    if comparison and not cross:
        raise ValueError("A cross-attention comparison needs a cross-attention episode")
    home = Apartment()
    case = Scenario(**report["fixture"])
    sim = ManipulatorBase(
        home,
        home.room("living_room").center,
        markers=((8, 4), (14, 4)),
        setup_scene=lambda root: populate(root, case),
        initialize=initialize,
    )
    cam = mj.MjvCamera()
    mj.mjv_defaultCamera(cam)
    options = mj.MjvOption()
    options.flags[mj.mjtVisFlag.mjVIS_RANGEFINDER] = False
    rows = [
        json.loads(line) for line in (folder / "trace.jsonl").read_text().splitlines()
    ]
    routes = iter(report["routes"])
    picks = iter(report["grasps"])
    route = pick = None
    if stills:
        stills.mkdir(parents=True, exist_ok=True)
    event = {"tool": "start", "observation": {}, "logits": {}}
    encoder = (
        subprocess.Popen(encoder_command(video), stdin=subprocess.PIPE)
        if video
        else nullcontext()
    )
    with encoder as pipe, mj.Renderer(sim.model, width=888, height=544) as renderer:
        for step, group in groupby(rows, key=lambda row: row["step"]):
            if step:
                event = report["events"][step - 1]
            tool = event["tool"]
            photo = None
            if tool in TRAVEL:
                route = next(routes)
            elif tool == "grasp":
                pick = {
                    **next(picks),
                    "index": 1 if pick is None else pick["index"] + 1,
                }
            elif tool == "inspect":
                with Image.open(folder / event["observation"]["image"]) as pic:
                    photo = pic.resize((290, 290))
            for phase, records in groupby(group, key=lambda row: row["phase"]):
                group_rows = list(records)
                if fusion and phase == "inspect":
                    if cross:
                        from ..cross.panels import CrossPanel

                        panel = CrossPanel(folder, group_rows[0], event)
                    else:
                        from ..rgbd.panels import SensorPanel

                        panel = SensorPanel(folder, group_rows[0], event)
                    if stills:
                        panel.frame(0.07).save(stills / f"{step:02d}-{phase}.png")
                    if video:
                        for k in range(68):
                            pipe.stdin.write(panel.frame(k / 68).tobytes())
                    continue
                stride = (
                    1
                    if phase == "travel" and event["observation"]["event"] == "obstacle"
                    else PHASES[phase][2]
                )
                selected = group_rows[:-1:stride] + group_rows[-1:]
                still = (
                    len(selected) // 2
                    if phase in ("travel", "carry")
                    else len(selected) - 1
                )
                if tool == "detour" and phase == "travel":
                    still = min(
                        range(len(selected)), key=lambda i: abs(selected[i]["x"] - 6.0)
                    )
                for index, row in enumerate(selected):
                    if not video and index != still:
                        continue
                    # Visualization only. Never feeds back into simulation or verification.
                    sim.data.qpos[:] = row["arm"]["qpos"]
                    if row["cart"]:
                        sim.data.mocap_pos[0] = row["cart"]
                    mj.mj_forward(sim.model, sim.data)
                    view(cam, row)
                    if (
                        pick
                        and pick["injected_offset_m"]
                        and phase in ("descend", "close", "release", "retreat")
                    ):
                        cam.lookat[:] = (
                            row["arm"]["cup"][0] + 0.035,
                            row["arm"]["cup"][1],
                            0.48,
                        )
                        cam.azimuth, cam.elevation, cam.distance = 298, -28, 0.55
                    renderer.update_scene(sim.data, camera=cam, scene_option=options)
                    last = index == len(selected) - 1
                    frame = compose(
                        renderer.render(),
                        row,
                        event,
                        route,
                        pick,
                        photo,
                        last,
                        fusion=fusion,
                        cross=cross,
                    )
                    if stills and index == still:
                        frame.save(stills / f"{step:02d}-{phase}.png")
                    if video:
                        pixels = frame.tobytes()
                        for _ in range(HOLD.get(phase, 1) if last else 1):
                            pipe.stdin.write(pixels)
        if comparison:
            from ..cross.panels import comparison as scoreboard

            end = scoreboard(comparison)
            if stills:
                end.save(stills / "comparison.png")
            if video:
                pixels = end.tobytes()
                for _ in range(110):
                    pipe.stdin.write(pixels)
    if video and encoder.returncode:
        raise RuntimeError("ffmpeg failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--episode", type=Path, default=Path("runs/autonomy/recovery"))
    parser.add_argument(
        "--out", type=Path, default=Path("runs/autonomy/HomeMate-autonomy.mp4")
    )
    parser.add_argument("--stills", type=Path)
    parser.add_argument(
        "--comparison",
        type=Path,
        help="Append a cross-attention summary.json results card",
    )
    parser.add_argument("--stills-only", action="store_true")
    args = parser.parse_args()
    if args.stills_only and not args.stills:
        parser.error("Provide --stills for stills-only rendering")
    if sys.platform.startswith("linux") and not os.getenv("DISPLAY"):
        os.environ.setdefault("MUJOCO_GL", "egl")
    render(
        args.episode,
        None if args.stills_only else args.out,
        args.stills,
        comparison=args.comparison,
    )

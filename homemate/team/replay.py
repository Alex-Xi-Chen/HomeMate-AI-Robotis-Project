"""Replay recorded qpos and cart poses. Camera motion affects presentation only."""

from __future__ import annotations

import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw

from ..autonomy.scene import Twin
from ..manipulation.replay import BG, BLUE, GOLD, GREEN, LINE, PANEL, SOFT, TEXT
from ..rgbd.panels import label
from .report import REPORT
from .scenes import cases

OUT = Path("runs/team-video")
# Each row gives a speed-up relative to the recorded 20 Hz samples.
STEPS = {
    1: (
        6,
        "导航",
        "先检查较近的边桌",
        "Qwen 从两个合法地点中选出边桌。底盘沿 A* 路径前进。",
    ),
    2: (1, "感知", "边桌上只有干扰物", "未检测到白杯，继续前往厨房。"),
    3: (2, "导航", "推车进入原定路线", "激光扫描与剩余路径相交，机器人先停车。"),
    4: (
        5,
        "导航",
        "绕开推车，前往厨房",
        "把阻塞格加入禁行集合，重新规划。NavFn 复核可达性。",
    ),
    5: (
        1,
        "感知",
        "厨房中有多个物体",
        "实例分割找到了候选杯，整幅画面的图文判断与局部判断有分歧。",
    ),
    6: (1, "反思", "换视角，丢弃旧位姿", "低速前移后停车，改用斜上方的相机重建点云。"),
    7: (1, "感知", "从新视角估计位姿", "根据新的点云估计杯径、朝向和夹爪间距。"),
    8: (
        4,
        "操作",
        "第一次抓取偏离杯心",
        "在仿真中注入 72 mm 横向偏差，检验抓空后的恢复动作。",
    ),
    9: (
        5,
        "操作",
        "松开夹爪，撤回机械臂",
        "两指未建立夹持力。收臂之后必须重新拍摄，旧位姿已经失效。",
    ),
    10: (1, "感知", "重新定位白杯", "从底盘里程计和新的 RGB-D 帧重建抓取位姿。"),
    11: (1, "反思", "复查目标身份", "复核视角与第一次抓取分开采集。"),
    12: (
        1,
        "感知",
        "复核通过，可以重试",
        "两次定位结果一致，许可仅对接下来的一次抓取有效。",
    ),
    13: (
        4,
        "操作",
        "第二次抓取并抬升",
        "MoveIt 2 规划关节轨迹，双指靠接触摩擦带起杯子。",
    ),
    14: (
        7,
        "导航",
        "保持夹持，运往客厅",
        "回程继续避开已发现的障碍，实时监测两侧夹指接触力。",
    ),
    15: (5, "操作", "把白杯放到客厅桌上", "放开夹爪后检查桌面支撑力、倾角及位置误差。"),
}


def pose(cam, row):
    x, y = row["x"], row["y"]
    step = row["step"]
    if step <= 4 or step == 14:
        cam.lookat[:] = (x, y, 0.16)
        cam.azimuth = 106
        cam.elevation = -59
        cam.distance = 3.45
    else:
        spread = 0.0
        t = row["time_s"]
        if step in (5, 6, 7, 8, 9, 10, 11, 12, 13):
            spread = np.clip(
                max((36 - t) / 2, min((t - 55) / 3, (61 - t) / 2), (t - 72.7) / 2), 0, 1
            )
            cam.azimuth = 316.0
        else:
            spread = np.clip(max((105 - t) / 2, (t - 115) / 4), 0, 1)
            cam.azimuth = 219
        cam.elevation = -18 - 4 * spread
        cam.distance = 0.68 + 0.74 * spread
        cam.lookat[:] = np.array(row["arm"]["cup"]) + [0, 0.015 + spread * 0.15, 0.06]


def overlay(scene, row, trial, speed):
    img = Image.new("RGB", (1280, 720), BG)
    d = ImageDraw.Draw(img)

    def t(x, y, text, size, color=TEXT, bold=False, anchor="lm"):
        label(d, x, y, text, size, color, bold, anchor)

    step = row["step"]
    _, role, title, caption = STEPS[step]
    t(40, 43, "HomeMate", 29, GREEN, True)
    t(241, 45, "D 组    /    空记忆复测", 22, SOFT)
    t(
        1240,
        44,
        f"MuJoCo  轨迹回放      {speed}×      {row['time_s']:.2f} s",
        20,
        SOFT,
        False,
        "rm",
    )
    d.line((40, 84, 1240, 84), fill=LINE, width=2)
    t(40, 131, f"{step:02d}    {title}", 34, TEXT, True)
    t(1238, 130, f"{role}智能体    /    安全许可已通过", 22, BLUE, False, "rm")
    img.paste(scene, (40, 175))
    d.rounded_rectangle((860, 175, 1240, 625), 15, PANEL)
    t(886, 208, "控制与接触反馈", 24, TEXT, True)
    t(1215, 209, "20 Hz", 19, SOFT, False, "rm")
    d.line((886, 240, 1214, 240), fill=LINE, width=2)
    h = row["h743"]
    arm = row["arm"]
    force = arm["contact_n"]
    values = [
        ("H743 状态", "就绪" if h["state"] == 3 else "停机"),
        ("指令确认序号", str(h["ack"])),
    ]
    if step <= 4:
        values.extend(
            [
                ("前向距离", f"{row['front_m']:.3f} m"),
                ("底盘线速度", f"{row['cmd_vel']['linear']:.2f} m/s"),
                ("重规划次数", str(int(step == 4))),
            ]
        )
    else:
        values.extend(
            [
                ("夹爪间距", f"{h['gap_mm']:.1f} mm"),
                ("左指接触力", f"{force.get('pad_a', 0):.2f} N"),
                ("右指接触力", f"{force.get('pad_b', 0):.2f} N"),
            ]
        )
    for j, (k, v) in enumerate(values):
        t(886, 274 + 49 * j, k, 21, SOFT)
        t(1215, 274 + 49 * j, v, 22, TEXT, True, "rm")
    d.line((886, 505, 1214, 505), fill=LINE, width=2)
    metric = "当前工具"
    value = trial["events"][step - 1]["tool"]
    accent = GREEN
    if step == 3 and row["phase"] == "brake":
        metric = "激光命中障碍"
        value = f"{trial['routes'][1]['range_m']:.3f} m"
        accent = GOLD
    if step == 4:
        metric = "绕开阻塞格"
        value = str(tuple(trial["routes"][1]["blocked_cell"]))
    if step in (8, 9):
        metric = "注入偏差"
        value = "72 mm"
        accent = GOLD
    if step in (13, 14):
        metric = "杯心抬升"
        value = f"{1000 * (arm['cup'][2] - 0.435):.1f} mm"
    if step == 15:
        metric = "客厅桌面支撑力"
        value = f"{force.get('delivery_top', 0):.2f} N"
    t(886, 550, metric, 21, SOFT)
    t(1214, 550, value, 24, accent, True, "rm")
    for j in range(15):
        x = 886 + 22 * j
        d.rounded_rectangle((x, 592, x + 17, 599), 3, fill=accent if j < step else LINE)
    d.rounded_rectangle((40, 658, 47, 690), 3, GREEN)
    t(66, 674, caption, 23, TEXT)
    return img


def render():
    import mujoco as mj

    from ..rgbd.audit import digest

    OUT.mkdir(parents=True, exist_ok=True)
    path = REPORT / "cold.zip"
    with ZipFile(path) as z:
        trial = json.loads(z.read("recovery/result.json"))
        rows = [json.loads(r) for r in z.read("recovery/trace.jsonl").splitlines()]
    if trial["status"] != "delivered" or len(trial["events"]) != 15:
        raise ValueError("This storyboard requires the published cold-start run")
    sim = Twin(cases()["recovery"])
    m = sim.model
    m.vis.quality.shadowsize = 1024
    m.vis.quality.offsamples = 2
    cam = mj.MjvCamera()
    opt = mj.MjvOption()
    opt.flags[mj.mjtVisFlag.mjVIS_RANGEFINDER] = False
    frames = []
    with mj.Renderer(m, width=800, height=450) as renderer:
        for step, (speed, *_) in STEPS.items():
            group = [r for r in rows if r["step"] == step]
            indices = list(range(0, len(group), speed))
            if indices[-1] != len(group) - 1:
                indices.append(len(group) - 1)
            for i in indices:
                row = group[i]
                sim.data.qpos[:] = row["arm"]["qpos"]
                sim.data.mocap_pos[0] = row["cart"]
                mj.mj_forward(m, sim.data)
                pose(cam, row)
                renderer.update_scene(sim.data, camera=cam, scene_option=opt)
                scene = Image.fromarray(renderer.render().copy())
                frame = overlay(scene, row, trial, speed)
                frame.save(OUT / f"{len(frames):04d}.png", compress_level=1)
                frames.append([step, row["phase"], row["time_s"]])
            print("Skill", step, len(frames), flush=True)
    (OUT / "manifest.json").write_text(
        json.dumps({"sha": digest(path.read_bytes()), "frames": frames})
    )


if __name__ == "__main__":
    render()

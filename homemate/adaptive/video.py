"""Assemble the rear delivery replay and measured comparisons into a Chinese demo."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from ..ablation.archive import decode
from ..ablation.panels import CORAL, page
from ..dispatch.replay import COLORS, SKILLS
from ..dispatch.video import record
from ..manipulation.replay import (
    BLUE,
    GOLD,
    GREEN,
    LINE,
    PANEL,
    SOFT,
    TEXT,
    encoder_command,
)
from ..rgbd.audit import require
from .geometry import verify_dock
from .replay import FRAMES, KEY, inputs
from .scenes import ROOT

VIDEO = Path("docs/media/HomeMate-Adaptive.mp4")


def still(i):
    with Image.open(FRAMES / f"{i:04d}.png") as f:
        return f.convert("RGB")


def intro():
    img, _, t = page(
        "智能技能调度    /    Built with Llama",
        "白杯靠着后挡板，机械臂还能抓稳吗？",
        "同一台机器人，同一只白杯。我们分开测试 Llama 的选择速度与机械臂的取杯路径。",
    )
    for i, (n, topic, title, color) in enumerate(
        (
            (22, "01   重新定位", "靠近和复核", GOLD),
            (216, "02   调整路径", "下探和抬升", GREEN),
        )
    ):
        x = 48 + 604 * i
        img.paste(
            still(n)
            .crop((48, 193, 792, 607))
            .resize((580, 323), Image.Resampling.LANCZOS),
            (x, 196),
        )
        t(x, 566, topic, 24, color, True)
        t(x + 580, 566, title, 24, TEXT, True, "rm")
    return img


def selector(z):
    img, d, t = page(
        "调度原理    /    Llama 3.2-3B",
        "只问一句，取杯时需要额外小心吗？",
        "每次都让模型重新打分。为控制耗时，选择较慢的 SmolVLA 需要更强的肯定信号。",
    )
    photo, a = record(z, "clear-express")
    same, b = record(z, "clear-delicate")
    require(
        photo.tobytes() == same.tobytes() and a["selected"] != b["selected"],
        "selector example",
    )
    img.paste(photo.resize((408, 408), Image.Resampling.LANCZOS), (48, 197))
    for i, (title, c) in enumerate((("加急配送", a), ("轻拿轻放", b))):
        y = 197 + i * 212
        d.rounded_rectangle((482, y, 1232, y + 196), 14, PANEL)
        t(510, y + 42, title, 26, TEXT, True)
        k = c["selected"]
        t(1203, y + 42, SKILLS[k], 27, COLORS[k], True, "rm")
        d.line((510, y + 80, 1203, y + 80), fill=LINE, width=2)
        t(510, y + 118, c["content"], 22, SOFT)
        gap = c["logits"]["smolvla"] - c["logits"]["diffusion"]
        t(
            510,
            y + 161,
            f"肯定分减否定分    {gap:.3f}       选择门槛    0.693",
            21,
            TEXT,
        )
    return img


def order(data):
    counts = data["order"]
    img, d, t = page(
        "候选顺序    /    同一批相机观测",
        "调换两个技能的顺序，选择还会改变吗？",
        "新版按固定含义绑定技能，注册顺序不会进入提示。测试没有改写问题，也没有交换肯定与否定的含义。",
    )
    for i, (key, title, a, b, color) in enumerate(
        (
            (
                "before",
                "旧版   /   选 A 或 B",
                "A   Diffusion Policy      B   SmolVLA",
                "A   SmolVLA      B   Diffusion Policy",
                CORAL,
            ),
            (
                "after",
                "新版   /   判断是否需要小心",
                "先注册 Diffusion Policy，再注册 SmolVLA",
                "先注册 SmolVLA，再注册 Diffusion Policy",
                GREEN,
            ),
        )
    ):
        y = 196 + 212 * i
        d.rounded_rectangle((48, y, 1232, y + 194), 13, PANEL)
        t(80, y + 43, title, 25, color, True)
        for j, s in enumerate((a, b)):
            t(80, y + 101 + 49 * j, ["原顺序", "调换后"][j], 22, SOFT)
            t(200, y + 101 + 49 * j, s, 22, TEXT)
        d.line((868, y + 31, 868, y + 163), fill=LINE, width=2)
        t(1052, y + 64, "选择改变次数", 21, SOFT, False, "mm")
        t(
            1052,
            y + 121,
            f"{len(counts['changed'][key])} / {counts['n']}",
            39,
            color,
            True,
            "mm",
        )
    return img


def dock(z, m):
    img, d, t = page(
        "后沿定位    /    加急配送",
        "底盘小步靠近，再用另一台相机确认白杯",
        "机器人先清除旧目标。复核时还要确认杯子位置一致、底盘停稳，并重新获得抓取许可。",
    )
    for i, (title, key, color) in enumerate(
        (("首次确认", "initial_reach_mm", GOLD), ("停稳复核", "rescan_reach_mm", GREEN))
    ):
        x = 48 + 604 * i
        rgb = decode(z, f"{KEY}-{i + 2}")[0]
        img.paste(
            Image.fromarray(rgb).resize((342, 342), Image.Resampling.LANCZOS), (x, 198)
        )
        t(x + 367, 247, title, 24, color, True)
        t(x + 367, 336, "杯心前向距离", 20, SOFT)
        t(x + 367, 390, f"{m[key]:.1f} mm", 30, TEXT, True)
        t(x + 367, 482, ("超过 550 mm", "进入抓取范围")[i], 21, color)
    d.line((48, 554, 1232, 554), fill=LINE, width=2)
    t(48, 587, f"实际移动   {m['advance_mm']:.2f} mm", 23, TEXT, True)
    t(652, 587, f"前进时最小激光测距   {m['min_range_mm']:.2f} mm", 23, TEXT, True)
    return img


def paths(data):
    img, d, t = page(
        "路径对照    /    相同起点和终点",
        "只靠近还不够，关节插值会让夹爪向后划弧",
        "曲线按规划点计算。负值表示夹爪包络越过挡板前平面，旧路径在下探前已被拦截。",
    )
    d.rounded_rectangle((48, 196, 813, 604), 14, PANEL)
    t(73, 233, "Diffusion Policy    /    夹爪到后挡板的间隙（mm）", 23, TEXT, True)
    for val in range(-4, 7, 2):
        y = 428 - 25 * val
        d.line((119, y, 780, y), fill=SOFT if val == 0 else LINE, width=2)
        t(96, y, str(val), 17, SOFT, False, "rm")
    for label, x in (("开始下探", 119), ("到达杯身", 780)):
        t(x, 565, label, 19, SOFT, False, "lm" if x == 119 else "rm")
    t(449, 565, "下探进度", 19, SOFT, False, "mm")
    for i, (curve, title, color, key) in enumerate(
        (
            ("joint_gap_mm", "原关节插值", CORAL, "original_min_mm"),
            ("radial_gap_mm", "腕部直线插值", GREEN, "new_min_mm"),
        )
    ):
        points = data["diagnostics"]["diffusion"][curve]
        line = [
            (119 + j * 661 / (len(points) - 1), 428 - v * 25)
            for j, v in enumerate(points)
        ]
        d.line(line, fill=color, width=5, joint="curve")
        x, y = line[points.index(min(points))]
        d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=color)
        y = 196 + 211 * i
        d.rounded_rectangle((837, y, 1232, y + 197), 14, PANEL)
        t(861, y + 41, title + "  ·  最小值", 22, color, True)
        d.line((861, y + 76, 1208, y + 76), fill=LINE, width=1)
        for j, k in enumerate(SKILLS):
            t(861, y + 112 + j * 48, SKILLS[k], 20, SOFT)
            t(
                1208,
                y + 112 + j * 48,
                f"{data['diagnostics'][k][key]:+.2f} mm",
                22,
                TEXT,
                True,
                "rm",
            )
    return img


def table(data, speed=False):
    if speed:
        img, d, t = page(
            "推理速度    /    单线程 CPU，预热后",
            "缩短提示后，选技能和生成动作各用多久？",
            "各组 20 次。每次先把选择与动作预测时间相加，再求中位数。计时不含感知、导航、安全检查和运动。",
        )
        labels = ("调度方式", "选技能中位数", "动作中位数", "合计中位数", "合计 P95")
        rows = (
            ("before", "旧版"),
            ("matched", "新版 · 同输入"),
            ("after", "新版 · 复核后"),
        )
    else:
        img, d, t = page(
            "闭环结果    /    12 个布局，各执行两种任务",
            "原来被拦下的两次后沿抓取都完成了配送",
            "另测四种后沿布局，每个布局各做两次配送。这八次不计入前后对比。",
        )
        labels = ("自动调度", "任务成功", "白杯抓稳", "正确送达", "正确拒抓")
        rows = (("before", "旧版"), ("after", "新版"), ("extra", "新增后沿测试"))
    xs = (70, 530, 758, 986, 1210)
    for i, (x, label) in enumerate(zip(xs, labels, strict=True)):
        t(x, 225, label, 22, SOFT, False, "rm" if i else "lm")
    for i, (key, name) in enumerate(rows):
        y = 301 + i * 89
        d.rounded_rectangle((48, y - 37, 1232, y + 37), 13, PANEL)
        if speed:
            r = data["timing"][key]
            fields = [
                f"{r[k][q]:,.1f} ms"
                for k, q in (
                    ("route_ms", "median"),
                    ("compute_ms", "median"),
                    ("total_ms", "median"),
                    ("total_ms", "p95"),
                )
            ]
        else:
            r = data["groups"][key]
            fields = [
                f"{r[k]} / {r[n]}"
                for k, n in (
                    ("pass_task", "tasks"),
                    ("lifts", "positive"),
                    ("correct_delivery", "positive"),
                )
            ]
            fields.append(
                f"{r['pass_task'] - r['correct_delivery']} / {r['negative']}"
                if r["negative"]
                else "无此任务"
            )
        for j, (x, v) in enumerate(zip(xs, [name, *fields], strict=True)):
            t(
                x,
                y,
                v,
                23,
                TEXT if j else (GOLD, GREEN, BLUE)[i],
                True,
                "rm" if j else "lm",
            )
    if speed:
        a, b = (data["timing"][k]["route_ms"]["median"] for k in ("before", "matched"))
        note = f"同输入下，选技能的中位耗时降低 {(1 - b / a) * 100:.1f}%。最后一行替换了两次后沿复拍的输入。"
    else:
        note = "抓稳率包含伸臂前被拦下的任务。只看实际伸爪，两版分别抓稳 18 / 18 和 20 / 20。"
    t(68, 576, note, 22, GREEN)
    return img


def make():
    idx = json.loads((FRAMES / "index.json").read_text())
    r, rows, source = inputs()
    require(
        source == idx["source"] and len(idx["frames"]) == 480, "invalid playback source"
    )
    data = json.loads((ROOT / "summary.json").read_text())
    require(
        [
            (x["pass_task"], x["lifts"], x["attempts"])
            for x in (data["groups"][k] for k in ("before", "after", "extra"))
        ]
        == [(22, 18, 18), (24, 20, 20), (8, 8, 8)],
        "review captions",
    )
    with ZipFile(ROOT / "after" / "auto.zip") as z:
        cards = {
            "intro": intro(),
            "selector": selector(z),
            "order": order(data),
            "dock": dock(z, verify_dock(r, rows)),
            "paths": paths(data),
            "results": table(data),
            "speed": table(data, True),
        }
    for k, v in {**cards, "lift": still(216), "advance": still(22)}.items():
        v.save(ROOT / (k + ".png"))
    parts = [
        ("intro", 100),
        ("selector", 120),
        ("order", 120),
        ("dock", 120),
        ("paths", 128),
        ("replay", 480),
        ("results", 132),
        ("speed", 120),
    ]
    with subprocess.Popen(encoder_command(VIDEO), stdin=subprocess.PIPE) as proc:
        for k, n in parts:
            if k == "replay":
                for i in range(n):
                    proc.stdin.write(still(i).tobytes())
            else:
                raw = cards[k].tobytes()
                for _ in range(n):
                    proc.stdin.write(raw)
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Movie encoding failed")
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            "34.1",
            "-t",
            "6.35",
            "-i",
            str(VIDEO),
            "-filter_complex",
            "fps=9,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=bayer",
            "-loop",
            "0",
            str(VIDEO.with_name(VIDEO.stem + "-preview.gif")),
        ],
        check=True,
    )


if __name__ == "__main__":
    make()

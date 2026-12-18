"""Produce a Chinese demo from verified Llama choices, qpos replays and measurements."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from ..ablation.panels import page
from ..imitation.archive import pick_input
from ..manipulation.replay import GOLD, GREEN, LINE, PANEL, SOFT, TEXT, encoder_command
from ..rgbd.audit import require
from .order import verify_order
from .profile import verify_profile
from .replay import COLORS, FRAMES, SKILLS, inputs
from .scenes import ROOT

VIDEO = Path("docs/media/HomeMate-Dispatch.mp4")
TITLES = {"auto": "Llama 自动选择", **{k: "固定 " + v for k, v in SKILLS.items()}}
ACCENTS = {"auto": GOLD, **COLORS}


def still(index):
    with Image.open(FRAMES / f"{index:04d}.png") as frame:
        return frame.convert("RGB")


def record(z, name):
    result = json.loads(z.read(name + "/result.json"))
    team = result["team"]
    rgb, _, _ = pick_input(z, name, result, team["inferences"][0])
    return Image.fromarray(rgb), team["dispatches"][0]


def intro():
    img, _d, t = page(
        "智能技能调度    /    Built with Llama",
        "让 Llama 3.2-3B 为白杯配送选择抓取技能",
        "比较自动选择与两种固定策略。每组都在同一批 12 个布局里执行加急配送和轻拿轻放。",
    )
    for i, (index, j, caption) in enumerate(
        ((115, "diffusion", "边桌单杯"), (394, "smolvla", "厨房混放"))
    ):
        x = 48 + 600 * i
        img.paste(
            still(index)
            .crop((48, 193, 792, 607))
            .resize((580, 323), Image.Resampling.LANCZOS),
            (x, 200),
        )
        t(x, 565, caption, 25, TEXT, True)
        t(x + 580, 565, SKILLS[j], 26, COLORS[j], True, "rm")
    return img


def selector(z):
    img, d, t = page(
        "任务变化    /    同一张边桌图像",
        "同一只白杯，换个配送要求会怎样？",
        "Llama 根据任务和观测描述给两个选项打分。数值是原始分数，分数更高的技能获得执行权。",
    )
    photo, a = record(z, "clear-express")
    second, b = record(z, "clear-delicate")
    require(
        photo.tobytes() == second.tobytes() and a["selected"] != b["selected"],
        "unpaired requests",
    )
    img.paste(photo.resize((408, 408), Image.Resampling.LANCZOS), (48, 197))
    for i, (label, decision) in enumerate((("加急配送", a), ("轻拿轻放", b))):
        y = 197 + i * 212
        d.rounded_rectangle((482, y, 1232, y + 196), 14, PANEL)
        t(512, y + 45, label, 26, TEXT, True)
        skill = decision["selected"]
        t(1202, y + 45, SKILLS[skill], 27, COLORS[skill], True, "rm")
        d.line((512, y + 84, 1202, y + 84), fill=LINE, width=2)
        for j, k in enumerate(SKILLS):
            t(512, y + 116 + 46 * j, SKILLS[k], 21, SOFT)
            t(
                1202,
                y + 116 + 46 * j,
                f"{decision['scores'][k]:.3f}",
                23,
                COLORS[k] if k == skill else SOFT,
                True,
                "rm",
            )
    return img


def market(z):
    order = json.loads((ROOT / "order.json").read_text())
    verify_order(order)
    require(
        any(
            c["scenario"] == "market-express"
            and c["reversed"] == "diffusion"
            and c["changed"]
            for c in order["cases"]
        ),
        "order example changed",
    )
    img, d, t = page(
        "场景变化    /    同一条加急请求",
        "两处光线都暗，为什么选择不同？",
        f"交换选项顺序后，{order['changed']} / {len(order['cases'])} 次选择改变。右图的厨房任务改选了 Diffusion Policy。",
    )
    for i, (key, label) in enumerate(
        (("shadow", "边桌正面"), ("market", "厨房第二视角"))
    ):
        photo, choice = record(z, key + "-express")
        x = 48 + 600 * i
        img.paste(photo.resize((316, 316), Image.Resampling.LANCZOS), (x, 196))
        t(x + 338, 231, label, 23, TEXT, True)
        evidence = choice["evidence"]
        t(x + 338, 281, f"检测到 {evidence['instances']} 个物体", 20, SOFT)
        for j, k in enumerate(SKILLS):
            t(x + 338, 347 + 94 * j, SKILLS[k], 19, SOFT)
            t(
                x + 338,
                388 + 94 * j,
                f"{choice['scores'][k]:.3f}",
                25,
                COLORS[k] if k == choice["selected"] else TEXT,
                True,
            )
        d.line((x, 537, x + 579, 537), fill=LINE, width=2)
        t(x, 577, "主管选择", 23, SOFT)
        t(
            x + 579,
            577,
            SKILLS[choice["selected"]],
            27,
            COLORS[choice["selected"]],
            True,
            "rm",
        )
    return img


def stop(data):
    img, d, t = page(
        "失败复盘    /    厨房台面后沿",
        "两种预测都被拦下，原因各不相同",
        "补充前臂与夹指的间隙检查后，后沿的 6 次任务都在伸臂前停止。全部计入失败。",
    )
    paired = {r["skill"]: r for r in data["rear_edge"] if r["mode"] == "auto"}
    require(
        set(paired) == set(SKILLS)
        and all(not r["new_segments"] for r in data["rear_edge"]),
        "rear outcomes",
    )
    with ZipFile(ROOT / "auto.zip") as z:
        photo, _ = record(z, "back-express")
    img.paste(photo.resize((408, 408), Image.Resampling.LANCZOS), (48, 197))
    for i, (skill, first, second) in enumerate(
        (
            (
                "diffusion",
                "接近、下探或抬升时，预计末端位置偏差超过 12 mm。",
                "原有检查在动作下发前拦截。",
            ),
            (
                "smolvla",
                f"预测轨迹中前臂与夹指最小间隙为 {paired['smolvla']['approach_clearance_mm']:.2f} mm。",
                "负值表示几何重叠。新增检查要求至少保留 1 mm。",
            ),
        )
    ):
        y = 197 + i * 212
        d.rounded_rectangle((482, y, 1232, y + 196), 14, PANEL)
        t(512, y + 45, SKILLS[skill], 27, COLORS[skill], True)
        t(512, y + 105, first, 22, TEXT)
        t(512, y + 153, second, 22, SOFT)
    return img


def table(data, profile=None):
    timing = profile is not None
    if timing:
        img, d, t = page(
            "推理速度    /    CPU 单线程，预热后",
            "自动调度多花了多少时间？",
            "每组复测 20 次。总耗时按每次选技能与生成动作之和统计，不含感知、导航、安全检查和执行。",
        )
        labels = ("抓取策略", "选技能 P50", "生成动作 P50", "合计 P50", "合计 P95")
    else:
        img, d, t = page(
            "任务表现    /    72 次闭环仿真",
            "三组各完成 22 项任务，成功率相同",
            "每组有 20 次白杯配送和 4 次无目标拒抓。实际伸爪的 18 次均抓稳，另 2 次在伸臂前停止。",
        )
        labels = ("抓取策略", "任务成功", "白杯抓稳", "正确送达", "正确拒抓")
    xs = (68, 542, 772, 994, 1212)
    for j, (x, lab) in enumerate(zip(xs, labels, strict=True)):
        t(x, 226, lab, 22, SOFT, False, "rm" if j else "lm")
    for i, (mode, title) in enumerate(TITLES.items()):
        y = 301 + 89 * i
        d.rounded_rectangle((48, y - 37, 1232, y + 37), 13, PANEL)
        r = data["modes"][mode]
        if timing:
            times = profile["summary"][mode]
            cells = [
                f"{times[k][metric]:,.2f} ms"
                for k, metric in (
                    ("route_ms", "median"),
                    ("compute_ms", "median"),
                    ("total_ms", "median"),
                    ("total_ms", "p95"),
                )
            ]
            if mode != "auto":
                cells[0] = "固定"
        else:
            cells = [
                f"{r[k]} / {r[n]}"
                for k, n in (
                    ("pass_task", "tasks"),
                    ("lifts", "positive"),
                    ("correct_delivery", "positive"),
                )
            ]
            cells.append(f"{r['pass_task'] - r['correct_delivery']} / {r['negative']}")
        for j, (x, v) in enumerate(zip(xs, [title, *cells], strict=True)):
            t(x, y, v, 23, TEXT if j else ACCENTS[mode], True, "rm" if j else "lm")
    a = data["modes"]["auto"]
    footer = (
        "P50 表示中位数，P95 表示第 95 百分位。调度只复用固定提示前缀。"
        if timing
        else f"自动组的 {a['action_calls']} 次选择中，Diffusion Policy 获选 {a['diffusion']} 次，SmolVLA 获选 {a['smolvla']} 次。"
    )
    t(68, 576, footer, 23, GREEN)
    return img


def make():
    index = json.loads((FRAMES / "index.json").read_text())
    require(
        index["sources"]
        == {key: inputs(key)[2] for key in ("clear-express", "market-express")},
        "replay sources",
    )
    data = json.loads((ROOT / "summary.json").read_text())
    profile = json.loads((ROOT / "profile.json").read_text())
    verify_profile(profile)
    require(
        all(
            (
                r["tasks"],
                r["pass_task"],
                r["positive"],
                r["lifts"],
                r["attempts"],
                r["grip_vetoes"],
            )
            == (24, 22, 20, 18, 18, 2)
            for r in data["modes"].values()
        ),
        "update the video narration for these results",
    )
    with ZipFile(ROOT / "auto.zip") as z:
        cards = {
            "intro": intro(),
            "selector": selector(z),
            "market": market(z),
            "safety": stop(data),
            "results": table(data),
            "speed": table(data, profile),
        }
    for key, img in {**cards, "lift": still(394), "detour": still(226)}.items():
        img.save(ROOT / (key + ".png"))
    parts = [
        ("intro", 100),
        ("selector", 120),
        ("clear", 150),
        ("detour", 128),
        ("market", 120),
        ("kitchen", 370),
        ("safety", 132),
        ("results", 140),
        ("speed", 140),
    ]
    require(
        len(index["frames"]) == 648 and sum(n for _, n in parts) == 1400, "movie length"
    )
    frame = 0
    with subprocess.Popen(encoder_command(VIDEO), stdin=subprocess.PIPE) as proc:
        for key, n in parts:
            if key in cards:
                raw = cards[key].tobytes()
                for _ in range(n):
                    proc.stdin.write(raw)
            else:
                for _ in range(n):
                    expected = "market" if key == "kitchen" else key
                    require(index["frames"][frame][0] == expected, "sequence")
                    proc.stdin.write(still(frame).tobytes())
                    frame += 1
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
            "13.1",
            "-t",
            "5.2",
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

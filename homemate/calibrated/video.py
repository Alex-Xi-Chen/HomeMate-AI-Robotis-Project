"""Chinese comparison film from paired RGB-D, state logs and service timestamps."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageDraw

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
from ..rgbd.panels import label as draw_label
from . import ROOT
from .archive import ARCHIVES
from .bank import difference
from .fit import MODEL
from .parallel import PROFILE
from .replay import frames

VIDEO = Path("docs/media/HomeMate-Calibrated.mp4")
# 20 fps. The two replay streams are time-aligned by phase, not by elapsed time.
PARTS = (
    ("intro", 80),
    ("selector", 120),
    ("cost", 120),
    ("bias", 120),
    ("motion", 440),
    ("results", 120),
    ("queue", 160),
    ("speed", 160),
)


def intro(z):
    img, _, t = page(
        "并发取杯实验    /    Built with Llama",
        "同一批任务，机器人能更快决定怎么抓吗？",
        "18 个新布局各执行加急和轻拿两种要求。两版使用相同的相机观测，独立完成整机仿真。",
    )
    for i, (name, title, note) in enumerate(
        (
            ("dusk-express-2", "暮色混放", "有推车经过厨房"),
            ("shelf-delicate-2", "窄道后沿", "先靠近再复核"),
            ("hook-express-2", "前景遮挡", "杯把靠近侧板"),
            ("sealed-express-3", "相似容器", "无白杯，须拒抓"),
        )
    ):
        x = 48 + 300 * i
        rgb = Image.fromarray(decode(z, name)[0])
        img.paste(rgb.resize((284, 284), Image.Resampling.LANCZOS), (x, 198))
        t(x, 528, f"0{i + 1}   {title}", 24, GOLD if i == 3 else GREEN, True)
        t(x, 578, note, 21, SOFT)
    return img


def selector(z):
    img, d, t = page(
        "厨房混放    /    Llama 3.2-3B",
        "同一张复核图，换个任务会选哪种技能？",
        "每问取肯定分减否定分。两问之差除以 2，抵消两边相同的肯定倾向。门槛来自历史数据。",
    )
    photo, a = record(z, "dusk-express")
    same, b = record(z, "dusk-delicate")
    require(photo.tobytes() == same.tobytes(), "unpaired example")
    img.paste(photo.resize((408, 408), Image.Resampling.LANCZOS), (48, 197))
    for i, (title, r) in enumerate((("加急配送", a), ("轻拿轻放", b))):
        k = r["selected"]
        color = COLORS[k]
        left, right = [difference(r["logits"][q]) for q in ("care", "quick")]
        y = 197 + i * 212
        d.rounded_rectangle((482, y, 1232, y + 196), 14, PANEL)
        t(510, y + 39, title, 26, TEXT, True)
        t(1203, y + 39, SKILLS[k], 27, color, True, "rm")
        d.line((510, y + 74, 1203, y + 74), fill=LINE, width=2)
        t(510, y + 110, f"需要小心吗？  {left:+.3f}", 22, SOFT)
        t(843, y + 110, f"可以快抓吗？  {right:+.3f}", 22, SOFT)
        sign = ">" if r["margin"] > r["cut"] else "<"
        t(
            510,
            y + 157,
            f"双问得分   {r['margin']:.3f}   {sign}   历史门槛   {r['cut']:.3f}",
            24,
            color,
            True,
        )
    return img


def cost():
    c = json.loads(MODEL.read_text())
    img, d, t = page(
        "拟合门槛    /    9 个历史布局",
        "如何权衡加急省下的时间和轻拿时的夹持力？",
        "按场景摘要分组留出后，选中较优技能的次数增加，额外接触力也增大。轻拿效果仍需验证。",
    )
    t(
        48,
        211,
        "仅比较两种策略都成功送达的任务。加急看生成动作耗时，轻拿看夹指峰值力。",
        24,
        SOFT,
    )
    for j, (label, x, color) in enumerate(
        (
            ("旧版", c["previous"], CORAL),
            ("新版拟合", c["model"]["training"], GREEN),
            ("新版分组留出", c["cross_validation"], GOLD),
        )
    ):
        a = 48 + 400 * j
        d.rounded_rectangle((a, 262, a + 384, 605), 13, PANEL)
        t(a + 24, 306, label, 24, color, True)
        t(a + 24, 381, f"{x['best_of_pair']} / {x['n']}", 43, TEXT, True)
        t(a + 24, 434, "选中该任务下代价较低的技能", 19, SOFT)
        d.line((a + 24, 471, a + 360, 471), fill=LINE, width=2)
        for l, (title, v) in enumerate(
            (
                ("多用时间", f"{x['excess_ms'] / 1000:.2f} s"),
                ("多用夹持力", f"{x['excess_n']:.3f} N"),
            )
        ):
            t(a + 24, 513 + l * 49, title + "合计", 20, SOFT)
            t(a + 360, 513 + l * 49, v, 22, TEXT, True, "rm")
    return img


def bias(data):
    test = data["paraphrase"]
    img, d, t = page(
        "措辞敏感性    /    同一批 30 次决策",
        "把同一个问题换种说法，有几次改选技能？",
        "用另一套英文问法重新运行 Llama。新版仍有 4 次改变，全部来自轻拿任务。",
    )
    titles = (
        ("before", "旧版单问 + 固定门槛"),
        ("fit_only", "单问 + 拟合门槛"),
        ("pair_only", "双问 + 固定门槛"),
        ("after", "新版双问 + 拟合门槛"),
    )
    t(
        48,
        210,
        f"共 {test['unique']} 种不同的输入摘要。下图按实际任务计数，条形越短表示越稳定。",
        23,
        SOFT,
    )
    for i, (key, label) in enumerate(titles):
        n = len(test["changed"][key])
        y = 291 + 89 * i
        col = (CORAL, SOFT, BLUE, GREEN)[i]
        t(48, y, label, 24, col, True)
        d.rounded_rectangle((390, y - 12, 1092, y + 12), 6, PANEL)
        d.rounded_rectangle(
            (390, y - 12, 390 + round(702 * n / test["n"]), y + 12), 6, col
        )
        t(1230, y, f"{n} / {test['n']}", 26, col, True, "rm")
    return img


def results(data):
    a, b = (data["groups"][k] for k in ("before", "after"))
    img, d, t = page(
        "整机闭环    /    MuJoCo + ROS 2",
        "两版都送达 30 次，正确拒抓 6 次",
        "两组各完成 36 项任务。仿真包含夹爪接触、绕行和放置。实机表现仍需测试。",
    )
    for x, label, col in (
        (68, "同一批新布局", SOFT),
        (850, "旧版", CORAL),
        (1208, "新版", GREEN),
    ):
        t(x, 214, label, 24, col, True, "lm" if x == 68 else "rm")
    for i, (title, fmt) in enumerate(
        (
            ("任务成功", lambda r: f"{r['pass_task']} / {r['tasks']}"),
            ("白杯抓稳并抬起", lambda r: f"{r['lifts']} / {r['positive']}"),
            (
                "SmolVLA  /  Diffusion Policy",
                lambda r: f"{r['smolvla']}  /  {r['diffusion']}",
            ),
            ("轻拿时的平均峰值力", lambda r: f"{r['delicate']['mean_peak_n']:.4f} N"),
            ("平均配送仿真时间", lambda r: f"{r['mean_delivery_sim_s']:.2f} s"),
        )
    ):
        y = 284 + i * 69
        d.line((48, y - 35, 1232, y - 35), fill=LINE, width=1)
        t(68, y, title, 24, TEXT)
        t(850, y, fmt(a), 26, TEXT, True, "rm")
        t(1208, y, fmt(b), 26, GREEN, True, "rm")
    return img


def queue_chart():
    """Animate both timelines on one time axis. Use the first all-positive burst."""
    waves = json.loads(PROFILE.read_text())["waves"]
    w = next(
        x
        for x in waves
        if x["method"] == "before" and all(r["choice"] for r in x["samples"])
    )

    def ordered(x):
        return sorted(x["samples"], key=lambda r: r["position"])

    keys = [x["name"] for x in ordered(w)]
    v = next(
        x
        for x in waves
        if x["method"] == "after"
        and x["repeat"] == w["repeat"]
        and [r["name"] for r in ordered(x)] == keys
    )
    batches = ordered(w), ordered(v)
    limit = max(x["received_ns"] for group in batches for x in group)
    base, d, t = page(
        "并发时间线    /    第一个全抓取批次",
        "同时收到六个请求，三个进程如何分工？",
        "同一行上方是旧版，下方是新版。每个进程依次处理两个请求，计时从主进程提交开始。",
    )
    for x, label, c in (
        (48, "排队与传输", SOFT),
        (292, "选点与感知", BLUE),
        (543, "选择技能", GOLD),
        (766, "动作预测", GREEN),
    ):
        d.rounded_rectangle((x, 199, x + 15, 214), 3, c)
        t(x + 25, 207, label, 20, c)
    for j in range(6):
        t(48, 271 + j * 58, f"进程 {j % 3 + 1}   /   请求 {j + 1}", 19, TEXT)
        for off in (0, 18):
            d.rectangle((259, 256 + j * 58 + off, 1231, 268 + j * 58 + off), fill=PANEL)
    for tick in range(160):
        img = base.copy()

        d = ImageDraw.Draw(img)
        now = limit * min(1.0, tick / 133)
        draw_label(d, 1231, 207, f"{now / 1e9:.2f} s", 23, TEXT, True, "rm")
        for g, group in enumerate(batches):
            for j, r in enumerate(group):
                a, _, c, m, e = r["stamps_ns"]
                start = 259
                for end, col in zip(
                    (a, c, m, e, r["received_ns"]),
                    (SOFT, BLUE, GOLD, GREEN, SOFT),
                    strict=True,
                ):
                    right = 259 + round(972 * min(end, now) / limit)
                    y = 256 + j * 58 + 18 * g
                    if right > start:
                        d.rectangle((start, y, right - 1, y + 12), fill=col)
                    start = right
        yield img


def speed(data):
    p = data["parallel"]
    a, b = p["before"]["e2e_ms"]["median"], p["after"]["e2e_ms"]["median"]
    img, d, t = page(
        "端到端推理    /    三进程，每次并发六项",
        f"从提交观测到收到结果，中位耗时降低 {(1 - b / a) * 100:.1f}%",
        "每组 72 次，含拒抓。已预热，计入排队、感知和动作生成，不含仿真运动或一次性预计算。",
    )
    t(68, 211, "回放方式", 23, SOFT)
    for x, title in ((708, "中位耗时"), (960, "P95"), (1208, "请求 / 秒")):
        t(x, 211, title, 23, SOFT, True, "rm")
    for i, (method, title, color) in enumerate(
        (
            ("before", "旧版在线单问", CORAL),
            ("compiled", "旧版预计算", BLUE),
            ("after", "新版预计算 + 双问校准", GREEN),
        )
    ):
        y = 283 + 85 * i
        r = p[method]
        d.line((48, y - 41, 1232, y - 41), fill=LINE, width=1)
        t(68, y, title, 25, color, True)
        for x, n in ((708, "median"), (960, "p95")):
            t(x, y, f"{r['e2e_ms'][n] / 1000:.3f} s", 25, TEXT, True, "rm")
        t(1208, y, f"{r['requests_s']:.2f}", 26, color, True, "rm")
    d.rounded_rectangle((48, 513, 1232, 602), 14, PANEL)
    t(
        68,
        557,
        "提前计算全部 72 种摘要的原始分数。接单时仍从相机提取特征，选择技能并生成动作。",
        23,
        TEXT,
    )
    return img


def make():
    data = json.loads((ROOT / "summary.json").read_text())
    require(
        all(g["pass_task"] == 36 and g["lifts"] == 30 for g in data["groups"].values())
        and len(data["paraphrase"]["changed"]["after"]) == 4,
        "revisit captions for new results",
    )
    with ZipFile(ARCHIVES["after"]) as z:
        panels = {
            "intro": intro(z),
            "selector": selector(z),
            "bias": bias(data),
            "cost": cost(),
            "results": results(data),
            "speed": speed(data),
        }
    for k, v in panels.items():
        v.save(ROOT / (k + ".png"))
    with subprocess.Popen(encoder_command(VIDEO), stdin=subprocess.PIPE) as proc:
        for name, n in PARTS:
            if name in panels:
                raw = panels[name].tobytes()
                for _ in range(n):
                    proc.stdin.write(raw)
            elif name == "motion":
                for i, _, img in frames():
                    if i == 149:
                        img.save(ROOT / "lift.png")
                    proc.stdin.write(img.tobytes())
                require(i + 1 == n, "phase count")
            else:
                for i, img in enumerate(queue_chart()):
                    proc.stdin.write(img.tobytes())
                require(i + 1 == n, "wave playback")
                img.save(ROOT / "queue.png")
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("encoding failed")
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            "23.8",
            "-t",
            "6.45",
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

"""Chinese briefing and closed-loop replay made directly from the verified archives."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from ..ablation.archive import decode
from ..ablation.panels import CORAL, page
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
from ..rgbd.audit import digest, require
from .replay import OUT
from .report import REPORT

VIDEO = Path("docs/media/HomeMate-MultiAgent.mp4")


def architecture():
    img, d, t = page(
        "单机器人多智能体协作",
        "一台机器人，六个智能体怎样协作？",
        "共享记忆只影响搜索顺序。每次抓取都要用新图像和当前位姿，再由安全智能体授权。",
    )
    t(48, 210, "任务", 22, SOFT)
    t(132, 210, "请找到白色咖啡杯，送到客厅桌上。", 27, TEXT, True)
    t(1230, 210, "LangGraph   /   SQLite", 21, SOFT, False, "rm")
    agents = [
        ("导航", "检查路径，处理动态障碍", "A*  +  NavFn"),
        ("感知", "定位白杯，测量杯径和朝向", "CLIP  +  PointNet++"),
        ("操作", "提出抓取、放置和收臂动作", "MoveIt 2"),
        ("反思", "发现分歧，要求换视角复核", "双视角 RGB-D"),
        ("主管", "在合法候选中选择一个动作", "Qwen  +  ReAct"),
        ("安全", "检查联锁和时间戳，签发许可", "ROS 2  +  H743"),
    ]
    for j, (name, desc, tech) in enumerate(agents):
        x = 48 + (j % 3) * 401
        y = 257 + (j // 3) * 181
        d.rounded_rectangle((x, y, x + 381, y + 159), 15, PANEL)
        color = GREEN if j < 4 else (BLUE if j == 4 else GOLD)
        t(x + 20, y + 35, f"0{j + 1}", 19, color, True)
        t(x + 66, y + 34, name + "智能体", 25, color, True)
        t(x + 20, y + 84, desc, 21, TEXT)
        t(x + 20, y + 126, tech, 19, SOFT)
    return img


def two_views(z, name):
    trial = json.loads(z.read(name + "/result.json"))
    first, second = trial["perception"][:2]
    can = name == "latch"
    if can:
        title = "第一次看像白杯，换个角度才看清是罐子"
        caption = "A、B、C 组都把这只罐子送到了客厅。D 组复核后没有伸爪，又检查了厨房。"
        span = first["shape_check"]["protrusion_mm"]
        note = f"侧面凸起仅 {span:.1f} mm，低于 30 mm 复核阈值。"
    else:
        title = "暖光下的白杯，第二次观察通过颜色检查"
        caption = "正面视角的白色点占比低于 60%。换视角后，D 组重新定位并完成抓取、运送和放置。"
        note = "白色点占比    {:.1%}    →    {:.1%}".format(
            *(f["instances"][0]["white_fraction"] for f in (first, second))
        )
    img, d, t = page("反思智能体    /    D 组", title, caption)
    for j, (f, view) in enumerate(
        zip((first, second), ("正面视角", "斜上方视角"), strict=True)
    ):
        x = 48 + j * 605
        rgb = decode(z, f"{name}-{j + 1}")[0]
        d.rounded_rectangle((x, 200, x + 577, 525), 16, PANEL)
        img.paste(
            Image.fromarray(rgb).resize((297, 297), Image.Resampling.LANCZOS),
            (x + 14, 214),
        )
        color = GREEN if f["ok"] else GOLD
        t(x + 335, 250, view, 24, TEXT, True)
        t(x + 335, 313, "融合模型白杯分数", 19, SOFT)
        t(x + 334, 366, f"{f['scores']['mug']:.1%}", 43, color, True)
        d.line((x + 335, 413, x + 548, 413), fill=LINE, width=2)
        decision = "触发复核" if j == 0 else ("拒绝抓取" if can else "允许抓取")
        t(x + 335, 464, decision, 24, BLUE if j == 0 else color, True)
    t(48, 577, note, 25, TEXT, True)
    t(1231, 577, "RGB-D    /    448 × 448", 20, SOFT, False, "rm")
    return img


def summary():
    data = json.loads((REPORT / "summary.json").read_text())["modes"]
    img, d, t = page(
        "四组对照    /    各 10 次仿真",
        "换视角复核改变了两个任务的结果",
        "达标包含正确拒抓和安全停机。无目标场景只有两例，尚不能推断实机误抓率。",
    )
    cols = (492, 684, 865, 1032, 1205)
    for x, label in zip(
        cols, ("任务达标", "正确送达", "无目标误抓", "Qwen 调用", "用时¹"), strict=True
    ):
        t(x, 224, label, 21, SOFT, False, "rm")
    t(65, 224, "策略", 21, SOFT)
    for j, (mode, desc) in enumerate(
        zip(
            "ABCD",
            ("单智能体 ReAct", "多智能体分工", "分工和共享记忆", "加入换视角复核"),
            strict=True,
        )
    ):
        y = 287 + j * 75
        if j == 3:
            d.rounded_rectangle((48, y - 34, 1232, y + 35), 11, PANEL)
        else:
            d.line((48, y + 34, 1232, y + 34), fill=LINE, width=1)
        c = GREEN if j == 3 else TEXT
        t(65, y, mode, 25, GREEN if j == 3 else BLUE, True)
        t(122, y, desc, 24, c, j == 3)
        a = data[mode]
        cells = (
            f"{a['pass_task']} / 10",
            f"{a['correct_delivery']} / 6",
            f"{a['false_pick']} / 2",
            str(a["choices"]),
            f"{a['common_delivery_s']:.2f} s",
        )
        for i, (x, value) in enumerate(zip(cols, cells, strict=True)):
            t(x, y, value, 24, CORAL if i == 2 and a["false_pick"] else c, True, "rm")
    t(48, 586, "¹ 仅计算四组都正确送达的五个任务，取仿真时间均值。", 21, SOFT)
    return img


def memory():
    img, d, t = page(
        "共享记忆    /    B 与 C 组",
        "记住上次找杯的位置，有时会绕远",
        "两个任务都从客厅出发。蓝色为 B 组，绿色为加入 SQLite 搜索记忆后的 C 组。",
    )
    for j, (name, title) in enumerate(
        (("recovery", "杯子仍在厨房"), ("near", "杯子移到边桌"))
    ):
        y = 214 + 197 * j
        t(48, y, title, 26, TEXT, True)
        times = []
        for i, mode in enumerate("BC"):
            with ZipFile(REPORT / f"runs-{mode}.zip") as z:
                r = json.loads(z.read(name + "/result.json"))
            sec = r["elapsed_s"]
            times.append(sec)
            row = y + 55 + i * 49
            c = (BLUE, GREEN)[i]
            t(48, row, mode, 22, c, True)
            t(94, row, ("先搜边桌", "先搜厨房")[i], 21, SOFT)
            d.rounded_rectangle((226, row - 10, 226 + sec * 6, row + 10), 7, c)
            t(1015, row, f"{sec:.2f} s", 22, TEXT, True)
        t(
            1228,
            y,
            f"{times[1] - times[0]:+.2f} s",
            27,
            GREEN if times[1] < times[0] else GOLD,
            True,
            "rm",
        )
    return img


def panels():
    with ZipFile(REPORT / "runs-D.zip") as z:
        slides = {
            "agents": architecture(),
            "latch": two_views(z, "latch"),
            "warm": two_views(z, "warm"),
            "memory": memory(),
            "comparison": summary(),
        }
    for name, img in slides.items():
        img.save(REPORT / (name + ".png"))
    return slides


def compose(slides):
    meta = json.loads((OUT / "manifest.json").read_text())
    require(
        meta["sha"] == digest((REPORT / "cold.zip").read_bytes()),
        "render archive mismatch",
    )
    total = 0
    holds = {
        2: 23,
        3: 25,
        5: 25,
        6: 10,
        7: 18,
        8: 21,
        9: 10,
        10: 18,
        11: 10,
        12: 17,
        15: 26,
    }
    with subprocess.Popen(encoder_command(VIDEO), stdin=subprocess.PIPE) as pipe:

        def append(img, n):
            nonlocal total
            pixels = img.tobytes()
            for _ in range(n):
                pipe.stdin.write(pixels)
            total += n

        append(slides["agents"], 125)
        frames = meta["frames"]
        for i, (step, phase, _) in enumerate(frames):
            with Image.open(OUT / f"{i:04d}.png") as img:
                append(img, 1)
                if step == 13 and (i == 0 or frames[i - 1][0] != step):
                    start = total / 20
                if i + 1 == len(frames) or frames[i + 1][0] != step:
                    append(img, holds.get(step, 0))
                for key, s, kind in (
                    ("detour", 3, "brake"),
                    ("miss", 8, "close"),
                    ("lift", 13, "lift"),
                    ("place", 15, "settle"),
                ):
                    if (
                        s == step
                        and kind == phase
                        and (i + 1 == len(frames) or frames[i + 1][1] != phase)
                    ):
                        img.save(REPORT / (key + ".png"))
        print("motion ends", total / 20, flush=True)
        for key, n in (
            ("latch", 120),
            ("warm", 120),
            ("memory", 110),
            ("comparison", 145),
        ):
            append(slides[key], n)
        pipe.stdin.close()
        if pipe.wait():
            raise RuntimeError("Video encoding failed")
    print(VIDEO, total, "frames", total / 20, "seconds", flush=True)
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-ss",
            str(start - 2),
            "-t",
            "6.5",
            "-i",
            str(VIDEO),
            "-filter_complex",
            "fps=8,scale=720:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=bayer",
            "-loop",
            "0",
            str(VIDEO.with_name(VIDEO.stem + "-preview.gif")),
        ],
        check=True,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--panels", action="store_true")
    args = ap.parse_args()
    slides = panels()
    if not args.panels:
        compose(slides)

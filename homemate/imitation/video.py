"""Generate a one-minute Chinese report from the archived experiments and qpos replay."""

from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from ..ablation.archive import decode
from ..ablation.panels import page
from ..manipulation.replay import (
    BLUE,
    GREEN,
    LINE,
    PANEL,
    SOFT,
    TEXT,
    encoder_command,
)
from ..rgbd.audit import require
from .assets import sha
from .profile import REFERENCE, summary
from .protocol import POLICIES, ROOT
from .replay import COLORS, MOVIE, TITLES, trace

VIDEO = Path("docs/media/HomeMate-Imitation.mp4")


def read(name):
    return json.loads((ROOT / (name + ".json")).read_text())


def still(index):
    with Image.open(MOVIE / f"{index:04d}.png") as frame:
        return frame.convert("RGB")


def intro():
    img, d, t = page(
        "机器人模仿学习    /    Built with Llama",
        "从寻找白杯到送上桌，谁来决定每一步？",
        "同一台六轴机器人，比较两位主管和三种抓取方法。底盘和夹爪使用 H743 软件在环。",
    )
    for j, (label, name, helptext) in enumerate(
        [
            (
                "01   先去哪儿找",
                "Llama 3.2-3B   /   Qwen2.5",
                "主管只在合法工具中选择。每轮清空历史，先找边桌或厨房。",
            ),
            (
                "02   看清目标",
                "CLIP   ×   PointNet++",
                "两种视角拍摄 RGB-D，融合图像和点云，估计杯子位置与宽度。",
            ),
            (
                "03   伸臂取杯",
                "SmolVLA   /   Diffusion Policy   /   MoveIt 2",
                "学习策略预测四个姿态，另一组用运动规划。三组都检查碰撞和双指接触。",
            ),
        ]
    ):
        y = 192 + j * 142
        d.rounded_rectangle((48, y, 1232, y + 128), 14, PANEL)
        t(74, y + 40, label, 24, COLORS[j], True)
        t(324, y + 40, name, 27, TEXT, True)
        t(324, y + 88, helptext, 21, SOFT)
    return img


def teaching():
    img, d, t = page(
        "示教数据    /    80 个独立布局",
        "用 MoveIt 2 在不同条件下示范取杯",
        "仅保留抬升至少 10 cm、双指夹稳且通过跟踪检查的示教。另有 4 次在感知阶段被拒绝。",
    )
    with ZipFile(ROOT / "expert.zip") as z:
        for j, (key, label) in enumerate(
            zip(
                ("000", "001", "002", "007"),
                ("正面相机", "苹果混放", "低照度", "斜视相机"),
                strict=True,
            )
        ):
            rgb = decode(z, "train-" + key)[0]
            x = 48 + 300 * j
            img.paste(
                Image.fromarray(rgb).resize((280, 280), Image.Resampling.LANCZOS),
                (x, 196),
            )
            t(x, 503, label, 24, TEXT, True)
            t(x + 278, 504, "# " + key, 20, SOFT, False, "rm")
    d.line((48, 539, 1232, 539), fill=LINE, width=2)
    for j, (lab, value) in enumerate(
        (
            ("训练示教", "61 / 64"),
            ("验证示教", "15 / 16"),
            ("动作标签", "4 姿态 × 7 维"),
        )
    ):
        x = 48 + j * 395
        t(x, 582, lab, 23, SOFT)
        t(x + 133, 581, value, 28, GREEN, True)
    return img


def curves():
    img, d, t = page(
        "模型训练    /    验证集 15 条轨迹",
        "两种策略各训练 1,800 步，关节角误差接近",
        "SmolVLA 冻结视觉语言骨干和动作专家，训练新输出头。Diffusion Policy 从头训练。",
    )
    left, right, top, bottom = 108, 764, 248, 550
    t(48, 206, "验证集关节角平均绝对误差    /    mrad", 22, SOFT)
    for j in range(5):
        y = bottom - j * (bottom - top) / 4
        t(left - 18, y, f"{0.8 * j:.1f}", 18, SOFT, False, "rm")
        d.line((left, y, right, y), fill=LINE, width=1)
    for step in (150, 600, 1200, 1800):
        t(
            left + (right - left) * (step - 150) / 1650,
            581,
            str(step),
            19,
            SOFT,
            False,
            "mm",
        )
    for j, policy in enumerate(POLICIES[1:], 1):
        data = read(policy)
        points = [
            (
                left + (right - left) * (p["step"] - 150) / 1650,
                bottom - (bottom - top) * p["joint_mae_mrad"] / 3.2,
            )
            for p in data["curve"]
        ]
        color = COLORS[j]
        d.line(points, fill=color, width=4)
        for x, y in points:
            d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=color)
        y = 206 + 198 * (j - 1)
        d.rounded_rectangle((825, y, 1232, y + 182), 15, PANEL)
        best = min(data["curve"], key=lambda item: item["normalized_mse"])
        t(849, y + 35, TITLES[j], 25, color, True)
        t(849, y + 91, f"{best['joint_mae_mrad']:.3f} mrad", 37, TEXT, True)
        t(849, y + 145, f"开度平均误差   {best['gap_mae_mm']:.3f} mm", 21, SOFT)
    return img


def routes():
    img, d, t = page(
        "两位主管    /    共用 MoveIt 2",
        "先搜哪张桌子，取决于主管的第一步选择",
        "每次开局都给出相同的两个选项。白杯在边桌时，Llama 路程短。白杯在厨房时，Qwen 更快。",
    )
    for j, (case, title) in enumerate(
        (("side", "白杯在边桌"), ("kitchen", "白杯在厨房"))
    ):
        y = 205 + j * 206
        t(48, y, title, 25, TEXT, True)
        t(1228, y, "配送仿真时间", 19, SOFT, False, "rm")
        for k, (head, info) in enumerate(
            (("llama", "Llama     先搜边桌"), ("qwen", "Qwen     先搜厨房"))
        ):
            with ZipFile(ROOT / f"{head}-moveit.zip") as z:
                r = json.loads(z.read(case + "/result.json"))
            seconds = r["elapsed_s"]
            tag = r["events"][0]["tool"]
            require(
                tag == ("visit_side" if not k else "visit_kitchen"),
                "unexpected search route",
            )
            yi = y + 59 + 59 * k
            color = (GREEN, BLUE)[k]
            t(48, yi, info, 23, color, True)
            d.rounded_rectangle((308, yi - 12, 308 + seconds * 7.44, yi + 12), 6, color)
            t(1228, yi, f"{seconds:.2f} s", 25, TEXT, True, "rm")
    return img


def comparison():
    data = read("summary")
    img, d, t = page(
        "闭环测试    /    6 组 × 12 个场景",
        "六组都送达了 10 只杯子，正确拒抓 2 次",
        "任务达标包括无目标拒抓。每组仅 10 次取杯，未观察到成功率差距，不能推断实机表现。",
    )
    labels = ("主管", "抓取方法", "任务达标", "首次抓稳", "正确送达", "配送均时")
    coords = (65, 256, 647, 840, 1036, 1218)
    for j, (x, label) in enumerate(zip(coords, labels, strict=True)):
        t(x, 209, label, 21, SOFT, False, "lm" if j < 2 else "rm")
    for i, (key, r) in enumerate(data.items()):
        head, arm = key.split("-")
        y = 264 + i * 59
        if head == "llama":
            d.rounded_rectangle((48, y - 27, 1232, y + 27), 10, PANEL)
        values = (
            "Llama 3.2" if head == "llama" else "Qwen2.5",
            TITLES[POLICIES.index(arm)],
            f"{r['pass_task']} / {r['n']}",
            f"{r['first_lift']} / {r['positive']}",
            f"{r['correct_delivery']} / {r['positive']}",
            f"{r['delivery_sim_s']:.2f} s",
        )
        for j, (x, value) in enumerate(zip(coords, values, strict=True)):
            c = COLORS[POLICIES.index(arm)] if j == 1 else TEXT
            t(x, y, value, 22, c, True, "lm" if j < 2 else "rm")
    return img


def speed():
    data = read("profile")
    require(data["reference"] == sha(REFERENCE), "different timing inputs")
    img, d, t = page(
        "单进程 CPU 复测    /    预热后中位数",
        "单次选点与抓取轨迹生成分别要多久？",
        "抓取生成不含执行和额外安全检查。MoveIt 2 计入逆解与路径规划。两栏独立计时。",
    )
    for j, (title, models, note) in enumerate(
        (
            (
                "主管选择工具",
                (("llama", "Llama 3.2-3B", GREEN), ("qwen", "Qwen2.5-0.5B", BLUE)),
                "同一英文提示，重复 10 次",
            ),
            (
                "生成一次抓取",
                tuple(zip(POLICIES, TITLES, COLORS, strict=True)),
                "同一批 10 个场景，各测 2 次",
            ),
        )
    ):
        x = 48 + 600 * j
        d.rounded_rectangle((x, 195, x + 581, 591), 15, PANEL)
        t(x + 25, 236, title, 25, TEXT, True)
        t(x + 25, 281, note, 20, SOFT)
        for i, (key, label, color) in enumerate(models):
            y = 339 + 87 * i
            v = summary(data[key]["samples_ms"])["median_ms"]
            require(math.isclose(v, data[key]["median_ms"]), "profile median")
            t(x + 25, y, label, 23, color, True)
            t(x + 556, y, f"{v:,.2f} ms", 26, TEXT, True, "rm")
            if i + 1 < len(models):
                d.line((x + 25, y + 43, x + 556, y + 43), fill=LINE, width=1)
    return img


def make(panels_only):
    info = json.loads((MOVIE / "index.json").read_text())
    require(
        info["sha"] == [trace(p, False)[0] for p in POLICIES], "replay source changed"
    )
    slides = [
        (intro(), 110),
        (teaching(), 120),
        (curves(), 120),
        (routes(), 132),
        (None, 458),
        (comparison(), 120),
    ]
    if not panels_only:
        slides.append((speed(), 140))
    for key, (frame, n) in zip(
        (
            "architecture",
            "teaching",
            "validation",
            "routes",
            "lift",
            "results",
            "speed",
        ),
        slides,
        strict=False,
    ):
        (frame or still(143)).save(ROOT / (key + ".png"))
    if panels_only:
        return
    require(len(info["frames"]) == 458 and sum(n for _, n in slides) == 1200, "length")
    with subprocess.Popen(encoder_command(VIDEO), stdin=subprocess.PIPE) as proc:
        for frame, n in slides:
            if frame:
                raw = frame.tobytes()
                for _ in range(n):
                    proc.stdin.write(raw)
            else:
                for i in range(n):
                    proc.stdin.write(still(i).tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Video encoding failed")
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            "26.1",
            "-t",
            "6.2",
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
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--panels-only", action="store_true")
    make(ap.parse_args().panels_only)

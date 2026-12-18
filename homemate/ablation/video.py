"""Re-render the actual paired joint traces. No inference, planning or simulated success flags."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import zipfile
from functools import partial
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from ..autonomy.scene import Twin
from ..manipulation.replay import BG, GREEN, LINE, PANEL, SOFT, TEXT, encoder_command
from ..rgbd.audit import digest, require
from ..rgbd.panels import label
from .archive import trace
from .panels import (
    COLOR,
    CORAL,
    NAME,
    SIZE,
    attention,
    challenge,
    comparison,
    gate,
    overview,
    page,
    row,
    training,
)
from .protocol import MODES, REPORT, RUNS
from .scene import fixtures

FILES = RUNS.parent / "frames"
VIDEO = Path("docs/media/HomeMate-Ablation.mp4")
PHASE = {
    "inspect": "观察",
    "approach": "接近",
    "descend": "下降",
    "close": "合爪",
    "lift": "抬升",
    "stow": "收臂",
    "hold": "保持",
}
CASES = (
    (
        "mug-occlusion-00",
        "前景挡板遮住部分杯身",
        "夹指接触力来自 MuJoCo。白杯需脱离桌面，在收臂后继续稳定夹持 0.5 秒。",
    ),
    (
        "mug-combined-00",
        "遮挡、侧光与多物体混放",
        "两个模型分别控制一次抓取。规划器会检查挡板和两个纸盒的碰撞风险。",
    ),
    (
        "mug-clean-11",
        "同一位姿，两次独立规划",
        "两组给出的位姿和夹爪开度相同。独立规划会产生不同的运动轨迹。",
    ),
)


def capture(sim, renderer, cam, opt, q, wide):
    import mujoco as mj

    sim.data.qpos[:] = q
    mj.mj_forward(sim.model, sim.data)
    target = sim.data.body("cup").xpos + [0, 0, 0.065]
    cam.lookat[:] = wide * np.array([4.8, -2.735, 0.516]) + (1 - wide) * target
    cam.distance = 0.55 + 0.68 * wide
    cam.azimuth = 215 - 7 * wide
    cam.elevation = -17.0 - 4 * wide
    renderer.update_scene(sim.data, camera=cam, scene_option=opt)
    return Image.fromarray(renderer.render().copy())


def motion(z, name, title, caption):
    import mujoco as mj

    sim = Twin(fixtures()[name], parked=True)
    cam = mj.MjvCamera()
    opt = mj.MjvOption()
    opt.flags[mj.mjtVisFlag.mjVIS_RANGEFINDER] = False
    rows = {m: row(z, name, m) for m in MODES}
    traces = {m: trace(z, m, name) for m in MODES}
    n = max(map(len, traces.values()))
    if n < 2:
        raise ValueError(f"No movement in {name}")
    base = Image.new("RGB", SIZE, BG)
    d = ImageDraw.Draw(base)
    t = partial(label, d)
    t(44, 45, "HomeMate", 29, GREEN, True)
    t(248, 45, title, 29, TEXT, True)
    t(1232, 45, name + "    /    3×", 20, SOFT, False, "rm")
    d.line((44, 86, 1236, 86), fill=LINE, width=2)
    t(44, 671, caption, 23, SOFT)
    for j, m in enumerate(MODES):
        x = 44 + 608 * j
        obs = rows[m]["observation"]
        score = obs["scores"]["mug"]
        t(x, 122, NAME[m], 27, COLOR[m], True)
        t(x + 583, 122, f"白杯概率   {score:.2%}", 21, SOFT, False, "rm")
        d.rectangle((x, 528, x + 583, 609), fill=PANEL)
    with mj.Renderer(sim.model, width=584, height=376) as renderer:
        for i in [*range(0, n - 1, 3), n - 1]:
            img = base.copy()
            d = ImageDraw.Draw(img)
            t = partial(label, d)
            for j, m in enumerate(MODES):
                x = 44 + 608 * j
                data = rows[m]
                k = min(i, len(data["series"]) - 1)
                _, phase, gap, _h, f1, f2, *_ = data["series"][k]
                # Dolly in after approach and back out during stow. Joint states are unmodified.
                w = max(0.0, 1 - k / 91.0, min(1.0, (k - (n - 73)) / 66.0))
                w = 0.5 - 0.5 * math.cos(w * math.pi)
                img.paste(capture(sim, renderer, cam, opt, traces[m][k], w), (x, 152))
                state = PHASE.get(phase, phase)
                color = COLOR[m]
                if k + 1 == len(data["series"]):
                    if data["outcome"] == "held":
                        state = "抓稳"
                    else:
                        color = CORAL
                        state = "失去夹持" if data["outcome"] == "grip_lost" else "停止"
                t(x + 17, 567, state, 24, color, True)
                t(x + 142, 567, f"开度 {gap:.1f} mm", 19, TEXT)
                t(x + 320, 567, f"双指 {f1:.1f} / {f2:.1f} N", 19, TEXT)
                d.line(
                    (x, 611, x + round(583 * (k + 1) / len(data["series"])), 611),
                    fill=color,
                    width=4,
                )
            yield img


def render():
    os.environ.setdefault("MUJOCO_GL", "egl")
    FILES.mkdir(exist_ok=True, parents=True)
    report = {"archive": digest((REPORT / "paired.zip").read_bytes()), "sequences": {}}
    with zipfile.ZipFile(REPORT / "paired.zip") as z:
        for name, head, caption in CASES:
            for i, frame in enumerate(motion(z, name, head, caption)):
                frame.save(FILES / f"{name}-{i:03d}.png", compress_level=1)
            report["sequences"][name] = i + 1
            print(name, i + 1, flush=True)
    (FILES / "manifest.json").write_text(json.dumps(report))


def conclusion():
    r = json.loads((REPORT / "locked-summary.json").read_text())
    item = r["overall"]
    paired = item["paired"]
    n = paired["n"]
    delta = paired["delta_pp"]
    img, d, t = page(
        "受控复测   /   120 组布局",
        "交叉注意力对抓稳率的贡献",
        "结果仅覆盖已标定的仿真台面。样本有限，未检出提升并不能排除其他工况存在差异。",
    )
    for j, m in enumerate(MODES):
        x = 48 + j * 609
        d.rounded_rectangle((x, 208, x + 574, 442), 18, fill=PANEL)
        t(x + 30, 253, NAME[m], 27, COLOR[m], True)
        a = item[m]
        t(x + 28, 327, f"{a['held'] / n:.2%}", 58, TEXT, True)
        t(x + 542, 327, f"{a['held']} / {n}   抓稳", 24, COLOR[m], True, "rm")
        t(
            x + 30,
            398,
            f"无白杯场景误抓    {a['false_held']} / {a['negatives']}",
            22,
            SOFT,
        )
    t(48, 502, f"抓稳率差值    {delta:+.2f} 个百分点", 32, GREEN, True)
    lo, hi = paired["ci95_pp"]
    t(
        1230,
        503,
        f"保守 95% 区间    [{lo:+.2f}, {hi:+.2f}] 个百分点",
        23,
        TEXT,
        False,
        "rm",
    )
    t(
        48,
        576,
        f"两组在 {r['checks']['same_commands']} 组布局上给出相同动作指令。当前实验未检出独立增益。",
        25,
        TEXT,
    )
    return img


def compose():
    index = json.loads((FILES / "manifest.json").read_text())
    require(
        index["archive"] == digest((REPORT / "paired.zip").read_bytes()),
        "Re-render archived trajectories",
    )
    with zipfile.ZipFile(REPORT / "paired.zip") as z:
        slides = {
            "scenes": overview(z),
            "attention": attention(z, "mug-combined-00"),
            "training": training(),
            "lighting": gate(z),
            "comparison": comparison(),
            "conclusion": conclusion(),
        }
    with zipfile.ZipFile(REPORT / "challenge.zip") as z:
        slides["challenge"] = challenge(z)
    for key, img in slides.items():
        img.save(REPORT / (key + ".png"))
    lengths = index["sequences"]
    # Three source samples per video frame at 20 Hz. Hold end frames to read the telemetry.
    program = (
        ("scenes", 100),
        ("attention", 110),
        ("training", 110),
        (CASES[0][0], 30),
        ("lighting", 112),
        (CASES[1][0], 30),
        (CASES[2][0], 48),
        ("comparison", 140),
        ("challenge", 138),
        ("conclusion", 140),
    )
    total = 0
    with subprocess.Popen(encoder_command(VIDEO), stdin=subprocess.PIPE) as pipe:
        for key, hold in program:
            if key in slides:
                frame = slides[key]
            else:
                for i in range(lengths[key]):
                    frame = Image.open(FILES / f"{key}-{i:03d}.png").convert("RGB")
                    pipe.stdin.write(frame.tobytes())
                    total += 1
                    if i == lengths[key] - 1:
                        frame.save(REPORT / (key + ".png"))
            pixels = frame.tobytes()
            for _ in range(hold):
                pipe.stdin.write(pixels)
            total += hold
        pipe.stdin.close()
        if pipe.wait():
            raise RuntimeError("Video encoding failed")
    print(VIDEO, total, total / 20, "seconds")
    start = sum(n for _, n in program[:3]) / 20
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-ss",
            str(start),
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
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "task", choices=("render", "compose", "all"), nargs="?", default="all"
    )
    a = p.parse_args()
    if a.task != "compose":
        render()
    if a.task != "render":
        compose()

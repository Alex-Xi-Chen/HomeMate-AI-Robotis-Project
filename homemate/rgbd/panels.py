"""Render recorded optical RGB-D, instance boxes and an orbit of the visible points."""

from __future__ import annotations

import math
from types import SimpleNamespace

import numpy as np
from PIL import Image, ImageDraw

from ..autonomy.scene import STATIONS
from ..manipulation.replay import BG, GOLD, GREEN, LINE, PANEL, SOFT, TEXT, font
from .cloud import split_instances


def label(draw, x, y, text, size, color=TEXT, bold=False, anchor="lm"):
    draw.text((x, y), text, font=font(size, bold), fill=color, anchor=anchor)


def heatmap(depth):
    values = np.clip((depth - 0.3) / 0.31, 0, 1)
    ramp = np.array(
        [[255, 204, 104], [65, 225, 192], [50, 136, 211], [46, 57, 107], [10, 25, 40]]
    )
    rgb = np.stack(
        [
            np.interp(values, np.linspace(0, 1, len(ramp)), channel)
            for channel in ramp.T
        ],
        axis=-1,
    )
    return Image.fromarray(rgb.astype(np.uint8))


class SensorPanel:
    def __init__(self, folder, row, event):
        obs = event["observation"]
        with np.load(folder / obs["scan"], allow_pickle=False) as data:
            items = split_instances(
                data["xyz"],
                data["rgb"],
                SimpleNamespace(**row),
                STATIONS[obs["target"]][1],
            )
            depth = heatmap(data["depth"])
        self.bg = Image.new("RGB", (1280, 720), BG)
        d = ImageDraw.Draw(self.bg)
        label(d, 28, 37, "HomeMate", 31, GREEN, True)
        label(d, 235, 38, "RGB-D 三维感知", 26, TEXT, True)
        label(
            d,
            1252,
            38,
            f"步骤 {event['step']:02d}     /     仿真 {row['time_s']:.2f} s",
            20,
            SOFT,
            True,
            "rm",
        )
        with Image.open(folder / obs["image"]) as raw:
            photo = raw.resize((376, 376))
        for x, title in [
            (26, "01    彩色图像"),
            (443, "02    深度图"),
            (860, "03    物体点云"),
        ]:
            d.rounded_rectangle((x, 78, x + 394, 519), 13, PANEL)
            label(d, x + 16, 108, title, 21, TEXT, True)
        self.bg.paste(photo, (35, 132))
        self.bg.paste(depth.resize((376, 376)), (452, 132))
        label(d, 817, 108, "近 → 远", 16, SOFT, False, "rm")
        for n, color in enumerate(["#ffc872", "#40dcc5", "#3288d3", "#303768"]):
            d.rectangle((655 + 16 * n, 102, 670 + 16 * n, 114), fill=color)
        points = []
        chosen = None
        for item, info in zip(items, obs["instances"], strict=True):
            ok = info["accepted"]
            if ok:
                chosen = info
            a, b, c, e = [round(v * 376 / 448) for v in info["bbox"]]
            color = GREEN if ok else GOLD
            d.rectangle((35 + a, 132 + b, 35 + c, 132 + e), outline=color, width=2)
            points.append((item.xyz, ok))
        self.points = points
        if points:
            merged = np.concatenate([p for p, _ in points])
            self.origin = (merged.min(0) + merged.max(0)) / 2
            self.scale = min(2220, 320 / np.linalg.norm(np.ptp(merged, axis=0)[:2]))
        label(
            d,
            1236,
            108,
            f"{sum(len(p) for p, _ in points):,} 点",
            17,
            SOFT,
            False,
            "rm",
        )
        top = chosen or max(obs["instances"], key=lambda i: i["points"], default=None)
        if top:
            for x, key, name in [(32, "clip", "CLIP"), (446, "pointnet", "PointNet++")]:
                val = top[key]["mug"]
                label(d, x, 557, name + "  ·  杯子得分", 19, SOFT)
                label(d, x + 380, 556, f"{val:.2%}", 23, TEXT, True, "rm")
                d.rounded_rectangle((x, 585, x + 380, 595), 5, LINE)
                if val > 0.005:
                    d.rounded_rectangle(
                        (x, 585, x + 380 * val, 595), 5, GREEN if chosen else GOLD
                    )
        label(d, 866, 557, "融合判定", 19, SOFT)
        label(
            d,
            1247,
            557,
            "允许抓取" if chosen else "继续寻找",
            24,
            GREEN if chosen else GOLD,
            True,
            "rm",
        )
        if chosen:
            p = chosen["pose"]
            sub = f"估计杯径 {p['diameter_mm']:.1f} mm     /     杯把偏角 {math.degrees(p['yaw_rad']):+.1f}°     /     夹爪目标 {p['gap_mm']:.1f} mm"
        else:
            sub = "当前台面未通过白杯验收，继续检查下一个候选位置"
        label(d, 28, 665, sub, 24, TEXT, True)
        label(d, 1252, 666, "单帧点云  ·  旋转查看", 17, SOFT, False, "rm")

    def frame(self, t):
        image = self.bg.copy()
        d = ImageDraw.Draw(image)
        angle = 0.22 + 0.60 * math.sin(2 * math.pi * t)
        u, v = math.cos(angle), math.sin(angle)
        m = np.array(
            [[-u, 0.32 * v, -0.95 * v], [v, 0.32 * u, -0.95 * u], [0, -0.95, -0.32]]
        )
        for pts, chosen in self.points:
            xyz = (pts - self.origin) @ m
            positions = xyz[:, :2] * self.scale + [1057, 317]
            for i in np.argsort(-xyz[:, 2]):
                x, y = positions[i]
                if not (863 < x < 1250 and 135 < y < 502):
                    continue
                factor = float(0.5 + 0.5 * np.clip(0.55 - xyz[i, 2] * 5, 0.0, 1.0))
                col = tuple(
                    int(k * factor)
                    for k in ((96, 245, 205) if chosen else (255, 189, 95))
                )
                d.ellipse((x - 1.45, y - 1.45, x + 1.45, y + 1.45), fill=col)
        return image

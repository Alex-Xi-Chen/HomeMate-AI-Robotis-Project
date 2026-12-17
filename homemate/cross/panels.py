"""Replay logged cross-attention. The overlays are descriptive, not saliency proofs."""

from __future__ import annotations

import json
import math
from types import SimpleNamespace

import numpy as np
from PIL import Image, ImageDraw

from ..autonomy.scene import STATIONS
from ..manipulation.replay import BG, BLUE, GOLD, GREEN, LINE, PANEL, SOFT, TEXT
from ..rgbd.cloud import split_instances
from ..rgbd.panels import label
from ..rgbd.perception import crop


def encode(values):
    """Scale within this view, so the colour bar describes relative attention."""
    v = np.asarray(values)
    scale = (v - v.min()) / max(np.ptp(v), 1.0e-8)
    ramp = np.array([[48, 84, 163], [41, 204, 191], [255, 204, 82], [255, 105, 68]])
    return np.stack(
        [np.interp(scale, np.linspace(0, 1, len(ramp)), c) for c in ramp.T], axis=-1
    ).astype(np.uint8)


def centroids(item):
    # Repeat the deterministic FPS on the exact sampled input. Map indices back into metres.
    import torch

    from ..rgbd.abstraction import farthest_point_sample

    torch.set_num_threads(1)
    x = torch.from_numpy(item.sample())
    y = x - x.mean(0)
    y = y / y.norm(dim=-1).amax().clamp_min(1.0e-6)
    first = farthest_point_sample(y[None], 40)[0]
    second = farthest_point_sample(y[first][None], 10)[0]
    return x[first[second]].numpy()


class CrossPanel:
    def __init__(self, folder, row, event):
        obs = event["observation"]
        with np.load(folder / obs["scan"], allow_pickle=False) as data:
            objects = split_instances(
                data["xyz"],
                data["rgb"],
                SimpleNamespace(**row),
                STATIONS[obs["target"]][1],
            )
        with Image.open(folder / obs["image"]) as raw:
            rgb = np.array(raw)
        self.bg = Image.new("RGB", (1280, 720), BG)
        d = ImageDraw.Draw(self.bg)
        label(d, 28, 36, "HomeMate", 31, GREEN, True)
        label(d, 235, 37, "双向交叉注意力", 27, TEXT, True)
        label(
            d,
            1250,
            37,
            f"步骤 {event['step']:02d}    /    仿真 {row['time_s']:.2f} s",
            20,
            SOFT,
            True,
            "rm",
        )
        for x, title in [
            (26, "01    相机与实例"),
            (443, "02    点云查询图像"),
            (860, "03    图像查询点云"),
        ]:
            d.rounded_rectangle((x, 76, x + 394, 525), 14, fill=PANEL)
            label(d, x + 15, 108, title, 21, TEXT, True)
        self.bg.paste(Image.fromarray(rgb).resize((376, 376)), (35, 132))
        label(d, 402, 108, f"{len(objects)} 个", 17, SOFT, False, "rm")
        label(d, 818, 108, "7 × 7", 17, BLUE, True, "rm")
        label(d, 1235, 108, "10 组", 17, BLUE, True, "rm")
        self.points = None
        if not objects:
            label(d, 640, 612, "空台面，继续寻找", 26, GOLD, True, "mm")
            return
        pairs = list(zip(objects, obs["instances"], strict=True))
        for item, record in pairs:
            if list(item.bbox) != record["bbox"] or len(item.xyz) != record["points"]:
                raise ValueError("Replay does not match the observed instances")
            box = tuple(
                (np.asarray(item.bbox) * 376 / 448).round().astype(int)
                + [35, 132, 35, 132]
            )
            d.rectangle(box, outline=GREEN if record["accepted"] else GOLD, width=3)
        item, record = max(
            pairs, key=lambda pair: (pair[1]["accepted"], len(pair[0].xyz))
        )
        frame = rgb if len(objects) == 1 else crop(rgb, item.bbox)
        weights = record["attention"]
        heat = Image.fromarray(encode(weights["cloud_to_image"][1:]).reshape(7, 7, 3))
        heat = heat.resize((376, 376), Image.Resampling.NEAREST)
        overlay = Image.blend(Image.fromarray(frame).resize((376, 376)), heat, 0.52)
        self.bg.paste(overlay, (452, 132))
        for i in range(1, 7):
            offset = round(376 * i / 7)
            d.line((452 + offset, 132, 452 + offset, 508), LINE)
            d.line((452, 132 + offset, 828, 132 + offset), LINE)
        self.center = (item.xyz.min(0) + item.xyz.max(0)) / 2
        self.points = item.xyz - self.center
        self.keys = centroids(item) - self.center
        self.colors = encode(weights["image_to_cloud"][1:])
        self.scale = min(2580, 325 / np.linalg.norm(np.ptp(item.xyz, axis=0)[:2]))
        label(d, 28, 563, "白杯得分", 21, SOFT)
        label(d, 159, 562, f"{record['score']:.2%}", 28, TEXT, True)
        pick = obs["ok"]
        label(
            d,
            409,
            562,
            "允许抓取" if pick else "继续寻找",
            22,
            GREEN if pick else GOLD,
            True,
            "rm",
        )
        label(d, 449, 562, "局部权重", 20, SOFT)
        label(d, 573, 562, "低", 18, TEXT)
        for i, col in enumerate(encode(np.arange(125))):
            d.line((608 + i, 556, 608 + i, 569), fill=tuple(col))
        label(d, 746, 562, "高", 18, TEXT)
        label(
            d,
            1248,
            562,
            "每个视图独立缩放  ·  4 个注意力头取平均",
            18,
            SOFT,
            False,
            "rm",
        )
        d.line((28, 602, 1252, 602), LINE, 2)
        if pick:
            pose = record["pose"]
            caption = f"杯径 {pose['diameter_mm']:.1f} mm     /     偏航 {math.degrees(pose['yaw_rad']):+.1f}°     /     夹爪目标 {pose['gap_mm']:.1f} mm"
        else:
            caption = "未找到通过检查的白杯，继续检查下一处台面"
        label(d, 29, 656, caption, 23, TEXT, True)
        label(
            d,
            1251,
            656,
            "CLIP   ×   PointNet++   /   Transformer",
            19,
            GREEN,
            True,
            "rm",
        )

    def frame(self, t):
        if self.points is None:
            return self.bg.copy()
        frame = self.bg.copy()
        draw = ImageDraw.Draw(frame)
        angle = 0.22 + 0.64 * math.sin(2 * math.pi * t)
        u, v = math.cos(angle), math.sin(angle)
        m = np.array(
            [[-u, 0.32 * v, -0.95 * v], [v, 0.32 * u, -0.95 * u], [0, -0.95, -0.32]]
        )
        xyz = self.points @ m
        loc = xyz[:, :2] * self.scale + [1057, 320]
        for idx in np.argsort(-xyz[:, 2]):
            x, y = loc[idx]
            if not (869 < x < 1243 and 140 < y < 510):
                continue
            factor = min(1, max(0.45, 0.78 - xyz[idx, 2] * 5))
            draw.ellipse(
                (x - 1.55, y - 1.55, x + 1.55, y + 1.55),
                fill=tuple(int(k * factor) for k in (105, 247, 222)),
            )
        for (x, y), col in zip(
            (self.keys @ m)[:, :2] * self.scale + [1057, 320], self.colors, strict=True
        ):
            draw.ellipse((x - 8, y - 8, x + 8, y + 8), fill=BG, outline=TEXT, width=2)
            draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=tuple(col))
        return frame


def comparison(path):
    result = json.loads(path.read_text())["all"]
    out = Image.new("RGB", (1280, 720), BG)
    d = ImageDraw.Draw(out)
    label(d, 57, 62, "HomeMate", 34, GREEN, True)
    label(d, 294, 63, "升级前后，同场景复测", 30, TEXT, True)
    n = result["fusion"]["targets"] + result["fusion"]["non_targets"]
    label(d, 1220, 64, f"MuJoCo   /   {n} 组配对场景", 21, SOFT, False, "rm")
    d.line((57, 119, 1223, 119), LINE, 2)
    for x, txt in [
        (58, "融合方式"),
        (477, "白杯抓稳"),
        (735, "非目标误抓"),
        (992, "感知中位数"),
    ]:
        label(d, x, 182, txt, 24, SOFT)
    for i, (mode, name) in enumerate(
        [("fusion", "原版  ·  分数融合"), ("cross", "新版  ·  双向交叉注意力")]
    ):
        values = result[mode]
        y = 286 + i * 132
        color = TEXT if i == 0 else GREEN
        d.rounded_rectangle((37, y - 54, 1243, y + 54), 15, fill=PANEL)
        label(d, 58, y, name, 28, color, True)
        label(d, 477, y, f"{values['held']} / {values['targets']}", 33, color, True)
        label(
            d,
            735,
            y,
            f"{values['wrong_holds']} / {values['non_targets']}",
            33,
            color,
            True,
        )
        label(d, 992, y, f"{values['timing']['median_ms']:.1f} ms", 33, color, True)
    label(d, 58, 548, "两版都保留白色、杯把方向和夹爪行程检查。", 24, TEXT)
    label(d, 58, 610, "感知计时含点云反投影，排除渲染、通信、规划与运动。", 21, SOFT)
    label(d, 58, 659, "软件在环仿真，结果仅适用于本组场景。", 21, SOFT)
    return out

"""Draw comparison panels directly from the training logs and verified physical trials."""

from __future__ import annotations

import json

from PIL import Image, ImageDraw

from ..manipulation.replay import BG, BLUE, GOLD, GREEN, LINE, PANEL, SOFT, TEXT, font
from .audit import MODES, PUBLISHED, validate_models, verify_bench

ORANGE = "#FF997D"


def canvas(title, sub, h):
    image = Image.new("RGB", (1440, h), BG)
    draw = ImageDraw.Draw(image)

    def text(x, y, s, size=25, color=TEXT, bold=False, anchor="lm"):
        draw.text((x, y), s, font=font(size, bold), fill=color, anchor=anchor)

    text(52, 48, "HomeMate", 30, GREEN, True)
    text(258, 49, title, 32, TEXT, True)
    text(1388, 50, sub, 22, SOFT, False, "rm")
    draw.line((52, 94, 1388, 94), fill=LINE, width=2)
    return image, draw, text


def comparison(folder):
    _, report = verify_bench(folder / "paired.zip")
    out, draw, t = canvas(
        "四种视觉方案的抓取表现", "MuJoCo   /   23 组配对场景   /   92 次试验", 675
    )
    t(56, 143, "视觉方案", 23, SOFT)
    t(335, 143, "白杯抓稳   ↑", 23, GREEN, True)
    t(682, 143, "非目标误发指令   ↓", 23, ORANGE, True)
    t(1155, 143, "总体正确   ↑", 23, TEXT, True, "rm")
    t(1380, 143, "感知中位数   ↓", 23, BLUE, True, "rm")
    names = ["单目 CLIP", "深度几何", "PointNet++", "多模态融合"]
    for index, (key, name) in enumerate(zip(MODES, names, strict=True)):
        y = 217 + index * 99
        data = report[key]
        if index == 3:
            draw.rounded_rectangle((34, y - 44, 1406, y + 44), 16, fill=PANEL)
        t(56, y, name, 29, GREEN if index == 3 else TEXT, True)
        for x, n, d, color in [
            (335, data["held_targets"], data["targets"], GREEN),
            (682, data["false_commands"], data["non_targets"], ORANGE),
        ]:
            for i in range(d):
                pitch = 14 if d == 15 else 26
                draw.rounded_rectangle(
                    (x + i * pitch, y - 15, x + i * pitch + pitch - 4, y + 15),
                    3,
                    fill=color if i < n else LINE,
                )
            t(x + 230, y, f"{n}/{d}", 27, color if n or d == 15 else GREEN, True)
        t(
            1155,
            y,
            f"{data['correct']}/{data['targets'] + data['non_targets']}",
            29,
            TEXT,
            True,
            "rm",
        )
        t(1380, y, f"{data['median_ms']:.1f} ms", 29, BLUE, True, "rm")
    draw.line((52, 585, 1388, 585), fill=LINE, width=2)
    t(
        54,
        628,
        "每格代表一个场景。白杯须抬升并稳定夹持，非目标须拒抓。计时不含渲染、通信与机械臂规划。",
        23,
        SOFT,
    )
    out.save(folder / "comparison.png")


def training(folder):
    validate_models(folder)
    out, draw, t = canvas(
        "PointNet++ 训练与测试", "三类物体   /   684 个视角   /   24 轮训练", 704
    )
    logs = [
        json.loads((folder / "training" / f"{v}.json").read_text())
        for v in ("msg", "ssg")
    ]
    t(54, 140, "逐轮验证集准确率", 27, TEXT, True)
    t(940, 140, "测试集混淆矩阵", 27, TEXT, True)
    t(1386, 140, "两种模型计数相同", 20, SOFT, False, "rm")
    for i, (name, color) in enumerate([("MSG", GREEN), ("SSG", BLUE)]):
        x = 475 + 155 * i
        draw.line((x, 140, x + 36, 140), fill=color, width=5)
        t(x + 48, 140, name, 23, color, True)

    def y(rate):
        return round(532 - rate * 320)

    for pc in range(0, 101, 20):
        level = y(pc / 100)
        draw.line((135, level, 830, level), fill=LINE, width=2)
        t(112, level, f"{pc}%", 20, SOFT, False, "rm")

    def xloc(epoch):
        return round(135 + 695 * (epoch - 1) / 23)

    for epoch in [1, 4, 8, 12, 16, 20, 24]:
        t(xloc(epoch), 562, str(epoch), 20, SOFT, False, "mm")
    for log, color in zip(logs, (GREEN, BLUE), strict=True):
        entries = log["epochs"]
        points = [(xloc(e["epoch"]), y(e["val_accuracy"])) for e in entries]
        draw.line(points, fill=color, width=4, joint="curve")
        for x, cy in points:
            draw.ellipse((x - 4, cy - 4, x + 4, cy + 4), fill=color)
        win = log["selected_epoch"]
        x, cy = points[win - 1]
        draw.ellipse((x - 9, cy - 9, x + 9, cy + 9), fill=BG, outline=color, width=4)
        t(x, cy - 25, f"第 {win} 轮", 18, color, True, "mm")
    labels = ["杯子", "苹果", "圆罐"]
    t(976, 213, "真值 / 预测", 18, SOFT, False, "mm")
    matrix = logs[0]["test"]["confusion"]
    if matrix != logs[1]["test"]["confusion"]:
        raise ValueError("Expected two matching test matrices")
    for i, name in enumerate(labels):
        t(1088 + 116 * i, 213, name, 22, SOFT, False, "mm")
        t(976, 290 + i * 108, name, 22, SOFT, False, "mm")
        for j, value in enumerate(matrix[i]):
            x, cy = 1088 + 116 * j, 290 + i * 108
            color = GREEN if i == j else GOLD if value else SOFT
            fill = "#18473F" if i == j else "#483829" if value else PANEL
            draw.rounded_rectangle((x - 53, cy - 49, x + 53, cy + 49), 12, fill=fill)
            t(x, cy, str(value), 32, color, True, "mm")
    draw.line((52, 605, 1388, 605), fill=LINE, width=2)
    t(
        52,
        654,
        "按物体尺寸分组划分数据。圆环标出验证集选中的权重。两种模型均将 2 份杯子点云误判为圆罐。",
        22,
        SOFT,
    )
    t(1386, 654, "142 / 144", 26, GREEN, True, "rm")
    out.save(folder / "training.png")


def failure(folder):
    """Show the separate instances which caused the rejected white mug."""
    import io
    import zipfile
    from types import SimpleNamespace

    import numpy as np

    from ..autonomy.scene import STATIONS
    from .cloud import split_instances

    trial = "mug-92-1"
    with zipfile.ZipFile(folder / "paired.zip") as z:
        event = json.loads(z.read(f"fusion/{trial}.json"))["observation"]
        with np.load(
            io.BytesIO(z.read(f"inputs/{trial}.npz")), allow_pickle=False
        ) as f:
            rgb, xyz, colors = f["rgb"], f["xyz"], f["colors"]
            x, y, yaw = f["odom"]
    odom = SimpleNamespace(x=x, y=y, yaw=yaw)
    parts = split_instances(xyz, colors, odom, STATIONS["side"][1])
    if event["ok"] or len(parts) != 2:
        raise ValueError("Expected a split handle in the archived trial")
    out, draw, t = canvas(
        "为什么这只白杯被拒抓", f"{trial}    /    直径 92 mm    /    偏航 0°", 627
    )
    t(50, 139, "相机图像", 25, TEXT, True)
    t(470, 139, "分割得到的两组点", 25, TEXT, True)
    t(912, 139, "两个候选均未通过检查", 25, ORANGE, True)
    out.paste(Image.fromarray(rgb).resize((380, 380)), (50, 180))
    draw.rounded_rectangle((468, 180, 858, 560), 14, fill=PANEL)
    draw.line((887, 180, 887, 560), fill=LINE, width=2)
    view = np.array([[-1.0, 0.0], [0.0, 0.23], [0.0, -0.97]])
    vertices = np.vstack([obj.xyz for obj in parts]) @ view
    centre = (vertices.min(0) + vertices.max(0)) / 2
    scale = 324 / np.ptp(vertices, axis=0).max()
    for index, (group, scores) in enumerate(
        zip(parts, event["instances"], strict=True)
    ):
        col = GREEN if index == 0 else GOLD
        if scores["points"] != len(group.xyz):
            raise ValueError("Segmentation differs from the recording")
        for u, v in (group.xyz @ view - centre) * scale + [663, 370]:
            draw.ellipse((u - 2, v - 2, u + 2, v + 2), fill=col)
        box = scores["bbox"]
        draw.rectangle(
            tuple((np.array(box) * 380 / 448).astype(int) + [50, 180, 50, 180]),
            outline=col,
            width=3,
        )
        y = 208 + index * 206
        name, reason = (
            ("杯身", "杯把方向未知，形状接近圆罐")
            if not index
            else ("杯把", "无法拟合出有效的杯身")
        )
        t(913, y, f"{name}     {scores['points']:,} 点", 26, col, True)
        t(
            913,
            y + 57,
            f"CLIP  {scores['clip']['mug']:.2%}     PointNet++  {scores['pointnet']['mug']:.2%}",
            22,
            TEXT,
        )
        t(913, y + 111, reason, 23, SOFT)
    draw.line((913, 366, 1388, 366), fill=LINE, width=2)
    out.save(folder / "failure.png")


if __name__ == "__main__":
    comparison(PUBLISHED)
    training(PUBLISHED)
    failure(PUBLISHED)

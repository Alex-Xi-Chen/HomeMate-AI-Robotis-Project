"""Figures from held-out predictions and paired physical trial archives."""

from __future__ import annotations

import io
import json
import zipfile

import numpy as np
from PIL import Image

from ..rgbd.plots import BG, BLUE, GOLD, GREEN, LINE, ORANGE, SOFT, TEXT, canvas
from .audit import BASE, DOCS, inputs


def training():
    data = json.loads((DOCS / "training.json").read_text())
    history = data["epochs"]
    out, d, t = canvas(
        "训练曲线与特征遮蔽试验", "640 对训练   /   160 对验证   /   160 对测试", 726
    )
    t(53, 150, "验证集交叉熵", 27, TEXT, True)
    t(745, 151, "数值越低越好", 20, SOFT, False, "rm")
    t(831, 150, "留出集分类结果", 27, TEXT, True)
    for i in range(5):
        y = 547 - 82 * i
        t(117, y, f"{i * 0.01:.2f}", 19, SOFT, False, "rm")
        d.line((138, y, 746, y), LINE, 2)
    points = []
    for row in history:
        epoch = row["epoch"]
        x = 138 + 608 * (epoch - 1) / (len(history) - 1)
        points.append((x, 547 - 8200 * row["val_loss"]))
        if epoch == 1 or epoch % 4 == 0:
            t(x, 577, str(epoch), 20, SOFT, False, "mm")
    d.line(points, BLUE, width=4, joint="curve")
    for j, (x, y) in enumerate(points, 1):
        d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=BLUE)
        if j == data["selected_epoch"]:
            d.ellipse((x - 10, y - 10, x + 10, y + 10), outline=GREEN, width=4, fill=BG)
            t(x + 25, y + 34, f"选中第 {j} 轮", 21, GREEN, True)
    for j, (name, stats, col) in enumerate(
        [
            ("完整模型", data["test"], GREEN),
            ("绕过注意力块", data["diagnostics"]["bypass_attention"], BLUE),
            ("遮蔽点云特征", data["diagnostics"]["without_xyz"], GOLD),
            ("遮蔽图像特征", data["diagnostics"]["without_rgb"], ORANGE),
        ]
    ):
        y = 224 + j * 99
        n, total = stats["correct"], stats["n"]
        t(832, y, name, 23, TEXT)
        t(1383, y, f"{n}/{total}     {n / total:.2%}", 23, col, True, "rm")
        d.rounded_rectangle((832, y + 26, 1383, y + 39), 6, fill=LINE)
        d.rounded_rectangle((832, y + 26, 832 + 551 * n / total, y + 39), 6, fill=col)
    d.line((53, 623, 1387, 623), LINE, 2)
    t(
        54,
        674,
        "遮蔽试验用训练集均值替代对应特征。所有对照共用同一组权重，未重新训练。",
        23,
        SOFT,
    )
    out.save(DOCS / "training.png")


def examples():
    out, d, t = canvas("哪两次决定变了", "同一帧输入   /   同一夹爪与位姿约束", 784)
    ids = ["mug-new-87-1", "mug-new-93-1", "mug-92-1"]
    captions = [
        "87 mm    /    紧邻苹果",
        "93 mm    /    紧邻苹果",
        "92 mm    /    杯把分离",
    ]
    with zipfile.ZipFile(DOCS / "paired.zip") as z, zipfile.ZipFile(BASE) as old:
        for i, (name, caption) in enumerate(zip(ids, captions, strict=True)):
            x = 51 + i * 460
            t(x, 145, caption, 25, TEXT, True)
            with np.load(io.BytesIO(inputs(z, old, name)), allow_pickle=False) as f:
                pic = Image.fromarray(f["rgb"])
            pic = pic.crop((0, 38, 448, 390)).resize((416, 327))
            out.paste(pic, (x, 191))
            for j, (key, legend) in enumerate([("fusion", "原版"), ("cross", "新版")]):
                row = json.loads(z.read(f"{key}/{name}.json"))
                body = max(row["observation"]["instances"], key=lambda v: v["points"])
                if j == 0:
                    a, b, c, e = body["bbox"]
                    box = (
                        x + a * 416 / 448,
                        191 + (b - 38) * 327 / 352,
                        x + c * 416 / 448,
                        191 + (e - 38) * 327 / 352,
                    )
                    d.rectangle(box, outline=GREEN if i < 2 else GOLD, width=3)
                y = 567 + j * 61
                t(x, y, legend, 23, SOFT)
                t(x + 124, y, f"{body['score']:.2%}", 25, TEXT, True)
                success = row["outcome"] == "held"
                assert success or row["outcome"] == "rejected"
                t(
                    x + 415,
                    y,
                    "抓稳" if success else "拒抓",
                    24,
                    GREEN if success else GOLD,
                    True,
                    "rm",
                )
    d.line((52, 682, 1387, 682), LINE, 2)
    t(
        51,
        731,
        "数字是框内杯身的模型得分。右图中，新版得分已超过 80%，但杯把方向不可见，系统仍拒绝抓取。",
        22,
        SOFT,
    )
    out.save(DOCS / "cases.png")


if __name__ == "__main__":
    training()
    examples()

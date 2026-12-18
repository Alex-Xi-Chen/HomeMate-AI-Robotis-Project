"""Chinese data panels for the report and video, drawn from the archived inputs."""

from __future__ import annotations

import json
from functools import partial

import numpy as np
from PIL import Image, ImageDraw

from ..cross.panels import encode
from ..manipulation.replay import BG, BLUE, GREEN, LINE, PANEL, SOFT, TEXT
from ..rgbd.panels import heatmap, label
from ..rgbd.perception import crop
from .archive import decode
from .protocol import CONDITIONS, MODES, REPORT

TITLES = ("常规台面", "前景遮挡", "复杂光照", "多物体混放", "三种干扰叠加")
COLOR = {"self": BLUE, "cross": GREEN}
NAME = {"self": "自注意力", "cross": "交叉注意力"}
CORAL = "#FF9D85"
SIZE = (1280, 720)


def page(section, heading, caption):
    img = Image.new("RGB", SIZE, BG)
    d = ImageDraw.Draw(img)
    t = partial(label, d)
    t(48, 46, "HomeMate", 29, GREEN, True)
    d.line((238, 33, 238, 61), fill=LINE, width=2)
    t(263, 47, section, 22, SOFT)
    t(1232, 47, "RGB-D    /    MuJoCo    /    MoveIt 2", 19, SOFT, False, "rm")
    d.line((48, 87, 1232, 87), fill=LINE, width=2)
    t(46, 143, heading, 41, TEXT, True)
    d.line((48, 628, 1232, 628), fill=LINE, width=2)
    t(48, 669, caption, 24, SOFT)
    return img, d, t


def row(z, name, mode="cross"):
    return json.loads(z.read(f"{mode}/{name}.json"))


def overview(z):
    img, _d, t = page(
        "交叉注意力消融实验",
        "交叉注意力能让机器人多抓稳几只杯子？",
        "每类场景有 16 个白杯布局和 8 个无目标布局。每次试验都从相同的停车位开始。",
    )
    t(
        48,
        208,
        "两组模型使用同一批 RGB-D 输入，独立执行识别、位姿估计和双指抓取。",
        25,
        SOFT,
    )
    for j, (c, idx) in enumerate(
        zip(CONDITIONS, ("11", "00", "00", "01", "03"), strict=True)
    ):
        name = f"mug-{c}-{idx}"
        rgb, _, _, _ = decode(z, name)
        x = 48 + j * 240
        img.paste(
            Image.fromarray(rgb).resize((224, 224), Image.Resampling.LANCZOS), (x, 270)
        )
        t(x, 539, f"0{j + 1}", 21, GREEN, True)
        t(x + 42, 539, TITLES[j], 24, TEXT, True)
        t(x, 586, name, 17, SOFT)
    return img


def training():
    log = json.loads((REPORT / "training.json").read_text())
    img, d, t = page(
        "六次独立训练",
        "两组训练结果有多接近？",
        "每个种子独立训练 16 轮，按验证集选权重。曲线为三个种子的均值，阴影表示范围。",
    )
    for j, (key, title, ymax) in enumerate(
        (("train_loss", "训练损失", 0.56), ("val_loss", "验证损失", 0.10))
    ):
        x = 120 + 600 * j
        t(x - 60, 218, title, 25, TEXT, True)

        def y(v, ymax=ymax):
            return 482 - round(216 * v / ymax)

        for tick in np.linspace(0, ymax, 5):
            yy = y(tick)
            d.line((x, yy, x + 480, yy), fill=LINE, width=1)
            t(x - 11, yy, f"{tick:.3f}" if j else f"{tick:.2f}", 16, SOFT, False, "rm")
        for k in (1, 4, 8, 12, 16):
            t(x + (k - 1) * 32, 506, str(k), 17, SOFT, False, "mm")
        for m in MODES:
            arr = np.array(
                [[e[key] for e in r["epochs"]] for r in log["runs"] if r["mode"] == m]
            )

            def line(v, origin=x, axis=y):
                return [(origin + i * 32, axis(val)) for i, val in enumerate(v)]

            layer = Image.new("RGBA", SIZE)
            ImageDraw.Draw(layer).polygon(
                line(arr.min(0)) + line(arr.max(0))[::-1], fill=COLOR[m] + "38"
            )
            img.paste(layer, (0, 0), layer)
            pts = line(arr.mean(0))
            d.line(pts, fill=COLOR[m], width=3)
            for px, py in pts:
                d.ellipse((px - 3, py - 3, px + 3, py + 3), fill=COLOR[m])
    for j, m in enumerate(MODES):
        x = 60 + j * 600
        v = log["ensemble"][m]
        t(x, 574, NAME[m], 25, COLOR[m], True)
        t(
            x + 168,
            574,
            f"留出集    {v['correct']} / {v['n']}     ·     {v['correct'] / v['n']:.2%}",
            24,
            TEXT,
        )
    return img


def attention(z, name):
    img, _d, t = page(
        "二维与三维特征对齐",
        "把点云局部特征投影到图像网格",
        "右图显示点群对图像块的平均注意力。暖色表示相对权重更高，权重本身不能证明抓取效果。",
    )
    rgb, depth, _, _ = decode(z, name)
    obs = row(z, name)["observation"]
    item = next(c for c in obs["instances"] if c["accepted"])
    patch = rgb if len(obs["instances"]) == 1 else crop(rgb, item["bbox"])
    w = item["attention"]["cloud_to_image"][1:]
    base = Image.fromarray(patch).resize((340, 340))
    overlay = Image.fromarray(encode(w).reshape(7, 7, 3)).resize(
        base.size, Image.Resampling.NEAREST
    )
    panel = Image.blend(base, overlay, 0.51)
    draw = ImageDraw.Draw(panel)
    for i in range(1, 7):
        a = round(340 * i / 7)
        draw.line((0, a, 340, a), fill=BG, width=1)
        draw.line((a, 0, a, 340), fill=BG, width=1)
    for i, (picture, head) in enumerate(
        zip(
            (Image.fromarray(rgb), heatmap(depth), panel),
            ("车载相机", "配准深度", "点群读取 7 × 7 图像块"),
            strict=True,
        )
    ):
        x = 48 + i * 422
        img.paste(picture.resize((340, 340)), (x, 210))
        t(x, 587, head, 25, GREEN if i == 2 else TEXT, True)
    return img


def gate(z):
    name = "mug-lighting-00"
    img, d, t = page(
        "拒抓复盘   /   " + name,
        "暖色侧光下，模型认出白杯却没有抓取",
        "两组共用相同的白色比例检查。杯壁出现暖色偏移后，通过颜色检查的点不足 60%。",
    )
    rgb, _, _, _ = decode(z, name)
    img.paste(Image.fromarray(rgb).resize((392, 392)), (48, 202))
    for j, m in enumerate((*MODES, "color")):
        o = row(z, name, m if j < 2 else "cross")["observation"]["instances"][0]
        value = o["score"] if j < 2 else o["white_fraction"]
        threshold = 0.8 if j < 2 else 0.6
        title = NAME[m] + "白杯概率" if j < 2 else "满足白色条件的点占比"
        y = 237 + 122 * j
        color = COLOR.get(m, CORAL)
        t(505, y, title, 26, TEXT, True)
        t(1222, y, f"{value:.1%}", 30, color, True, "rm")
        d.rounded_rectangle((505, y + 36, 1223, y + 53), 7, fill=LINE)
        d.rounded_rectangle(
            (505, y + 36, 505 + round(718 * value), y + 53), 7, fill=color
        )
        cut = 505 + round(718 * threshold)
        d.line((cut, y + 27, cut, y + 61), fill=TEXT, width=3)
        t(cut, y + 79, f"阈值 {threshold:.0%}", 17, SOFT, False, "mm")
    return img


def comparison():
    first, locked = [
        json.loads((REPORT / name).read_text())
        for name in ("summary.json", "locked-summary.json")
    ]
    img, d, t = page(
        "抓取成功率   /   按场景配对",
        "把运动规划造成的差异单独检验",
        "右侧复测只在初始关节角和目标完全相同时共用轨迹。每次抓取都重新运行控制器与接触仿真。",
    )
    t(48, 216, "抓稳数 / 白杯数", 21, SOFT)
    for j, head in enumerate(("独立规划", "相同指令共用轨迹")):
        x = 292 + j * 485
        t(x, 216, head, 23, TEXT, True)
        for k, m in enumerate(MODES):
            t(x + k * 222, 259, NAME[m], 20, COLOR[m], True)
    for j, key in enumerate((*CONDITIONS, "overall")):
        y = 307 + 52 * j
        if j == 5:
            d.rounded_rectangle((36, y - 24, 1230, y + 26), 9, fill=PANEL)
        t(48, y, (*TITLES, "合计")[j], 24, TEXT, j == 5)
        for i, summary in enumerate((first, locked)):
            for k, m in enumerate(MODES):
                x = 292 + i * 485 + k * 222
                r = summary[key][m]
                t(x, y, f"{r['held']:>2} / {r['targets']}", 22, COLOR[m], True)
                d.rounded_rectangle((x + 91, y - 6, x + 188, y + 6), 5, fill=LINE)
                d.rounded_rectangle(
                    (
                        x + 91,
                        y - 6,
                        x + 91 + round(97 * r["held"] / r["targets"]),
                        y + 6,
                    ),
                    5,
                    fill=COLOR[m],
                )
    return img


def challenge(z):
    img, _, t = page(
        "外观相似物体   /   额外 40 组",
        "带侧扣的密封罐也可能被当成白杯",
        "两组都抓稳 19 / 20 个短把白杯，也都误抓 1 / 20 个密封罐。额外测试单独统计。",
    )
    for j, (name, title) in enumerate(
        [
            ("mug-extra-lighting-3", "短把白杯  ·  抓稳"),
            ("can-extra-lighting-3", "带扣密封罐  ·  误抓"),
            ("can-extra-clean-3", "另一只密封罐  ·  拒抓"),
        ]
    ):
        x = 48 + j * 418
        rgb, _, _, _ = decode(z, name)
        img.paste(Image.fromarray(rgb).resize((300, 300)), (x, 196))
        t(x, 533, title, 24, CORAL if j == 1 else TEXT, True)
        r = json.loads(z.read(name + ".json"))
        a, b = [r[m]["observation"]["scores"]["mug"] for m in MODES]
        t(x, 581, f"白杯概率   {a:.1%}   /   {b:.1%}", 20, SOFT)
    t(1230, 151, "自注意力   /   交叉注意力", 19, SOFT, False, "rm")
    return img

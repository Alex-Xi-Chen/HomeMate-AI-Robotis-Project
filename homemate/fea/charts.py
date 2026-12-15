"""Draw release figures from computed fields, without altering the simulation."""

from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.font_manager import FontProperties, fontManager

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .view import BACKGROUND, MAP, make_grid, render, write_vtu

NAVY = "#142f49"
TEAL = "#00776e"
GRAY = "#435e71"
BLUE = "#24679b"
GOLD = "#bc5525"
LABEL = {
    "HOME": "空载收纳",
    "LIFT": "持杯",
    "REACH": "近水平伸臂",
    "TILT": "倾斜",
    "HOLD": "静止夹持",
    "RAISE": "向上加速",
}
AMPLIFY = {"L01": 30, "L02": 100, "L03": 150, "L04": 40, "L05": 160, "G11": 200, "B04": 1500}


def fonts(font=None):
    font = font or Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
    fontManager.addfont(str(font))
    plt.rcParams["font.family"] = FontProperties(fname=font).get_name()


def selected(record):
    return max(record["meshes"][-1]["results"], key=lambda r: r["vm_peak_MPa"])


def title(fig, name, subtitle):
    fig.text(0.045, 0.914, name, fontsize=20, weight="bold", color=NAVY)
    fig.text(0.046, 0.851, subtitle, fontsize=11.8, color=GRAY)
    fig.add_artist(plt.Line2D([0.045, 0.955], [0.815, 0.815], color="#cad9e1", linewidth=0.9))


def component(out, folder, record):
    code = record["code"]
    last = record["meshes"][-1]
    result = selected(record)
    case = result["case"]
    with np.load(out / f"{code}.npz") as data:
        grid = make_grid(data, case)
    write_vtu(grid, out / f"{code}-{case}.vtu")
    fig = plt.figure(figsize=(12, 7.2), facecolor=BACKGROUND)
    title(
        fig,
        f"{code}   {record['part']}   /   {LABEL[case]}",
        f"HomeMate   Rev B      ·      {record['material']}      ·      {last['elements']:,} 个二次四面体      ·      {last['nodes']:,} 个节点",
    )
    amp = AMPLIFY[code]
    for i, (key, heading, scale) in enumerate(
        [
            ("vm_p99_MPa", "单元中心等效应力   /   MPa", 0),
            ("max_mm", "位移幅值   /   mm", amp),
        ]
    ):
        anchor = 0.045 + i * 0.487
        limit = result[key]
        fig.text(anchor, 0.75, heading, color=NAVY, fontsize=14, weight="bold")
        ax = fig.add_axes((anchor - 0.014, 0.19, 0.45, 0.55))
        ax.imshow(render(grid, code, scale, limit))
        ax.axis("off")
        bar = fig.add_axes((anchor, 0.175, 0.417, 0.022))
        bar.imshow(np.linspace(0, 1, 256)[None, :], aspect="auto", cmap=MAP, extent=(0, 1, 0, 1))
        ticks = np.linspace(0, 1, 5)
        labels = [f"{limit * n:.4f}" if i else f"{limit * n:.2f}" for n in ticks]
        labels[0] = "0"
        if i == 0:
            labels[-1] = "≥ " + labels[-1]
        bar.set_xticks(ticks, labels)
        bar.tick_params(axis="x", length=0, pad=5, labelsize=11, colors=GRAY)
        bar.set_yticks([])
        bar.spines[:].set_visible(False)
        note = (
            f"色标上限为体积 P99，积分点峰值 {result['vm_peak_MPa']:.2f} MPa"
            if not scale
            else f"变形放大 {scale} 倍，灰线为原形，色标为真实计算值"
        )
        fig.text(anchor, 0.049, note, color=GRAY, fontsize=11.3)
    fig.savefig(folder / f"{code}.png", dpi=155)
    plt.close(fig)


def convergence(folder, records):
    fig = plt.figure(figsize=(12, 6.4), facecolor=BACKGROUND)
    title(
        fig,
        "网格加密对计算结果的影响",
        "各零件取最细网格峰值应力最大的工况    /    比较最后两档网格的绝对差，除以最细网格结果",
    )
    labels = [row["code"] + "  " + row["part"] for row in records]
    ax = fig.add_axes((0.167, 0.125, 0.78, 0.585))
    for j, (key, name, color, marker) in enumerate(
        [
            ("max_mm", "最大位移", TEAL, "o"),
            ("vm_p99_MPa", "体积 P99 应力", BLUE, "s"),
            ("vm_peak_MPa", "积分点峰值应力", GOLD, "D"),
        ]
    ):
        changes = []
        for row in records:
            final = selected(row)
            prev = next(m for m in row["meshes"][-2]["results"] if m["case"] == final["case"])
            changes.append(100 * abs(prev[key] / final[key] - 1))
        ax.scatter(
            changes,
            np.arange(len(labels)) + (j - 1) * 0.18,
            s=58,
            marker=marker,
            color=color,
            label=name,
            zorder=3,
        )
    ax.set_yticks(range(len(labels)), labels)
    ax.invert_yaxis()
    ax.tick_params(length=0, labelsize=11, colors=NAVY, pad=9)
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:g}%")
    ax.set_xlim(0, ax.get_xlim()[1])
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#d2e0e7")
    ax.spines[:].set_visible(False)
    ax.legend(
        loc="lower left",
        bbox_to_anchor=(-0.03, 1.01),
        ncols=3,
        frameon=False,
        fontsize=11.3,
        labelcolor=NAVY,
    )
    fig.savefig(folder / "convergence.png", dpi=155)
    plt.close(fig)

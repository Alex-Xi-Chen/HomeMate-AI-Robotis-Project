"""Render the two README charts from the checked-in simulation records."""

import argparse
import json
from pathlib import Path
from zipfile import ZipFile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties, fontManager

HERE = Path(__file__).resolve().parent
INK = "#123047"
DARK = "#476579"
TEAL = "#008376"
NAVY = "#315e9c"
GOLD = "#bc5825"
GRID = "#dfe9ee"


def common(ax):
    ax.spines[:].set_visible(False)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.tick_params(axis="both", colors=DARK, length=0, labelsize=11, pad=7)
    ax.set_axisbelow(True)


def contacts():
    with ZipFile(HERE.parent / "manipulation" / "episodes.zip") as archive:
        rows = [json.loads(s) for s in archive.read("mug/trace.jsonl").splitlines()]
    t = [r["time_s"] for r in rows]
    forces = [r["arm"]["contact_n"] for r in rows]
    grasp = [min(v.get("pad_a", 0), v.get("pad_b", 0)) for v in forces]
    load = [v.get("kitchen_top", 0) + v.get("delivery_top", 0) for v in forces]
    heights = [100 * (r["arm"]["cup"][2] - 0.055 - 0.38) for r in rows]
    fig, axes = plt.subplots(3, 1, figsize=(12, 6.15), sharex=True)
    fig.subplots_adjust(left=0.17, right=0.96, top=0.76, bottom=0.14, hspace=0.32)
    fig.text(0.042, 0.906, "从夹紧到松开，杯子的支撑如何转移？", color=INK, fontsize=20, weight="bold")
    fig.text(
        0.043,
        0.84,
        "MuJoCo 物理回放    /    160 g 自由杯体    /    截取第 27 至 72.55 秒",
        color=DARK,
        fontsize=11.5,
    )
    carry = [r["time_s"] for r in rows if r["phase"] == "deliver_item"]
    for ax, (label, y, limit, ticks, color) in zip(
        axes,
        [
            ("双指较小\n法向力 / N", grasp, 15, [0, 6, 12], TEAL),
            ("杯底高度\n相对台面 / cm", heights, 22, [0, 10, 20], NAVY),
            ("桌面\n支撑力 / N", load, 1.9, [0, 0.8, 1.6], GOLD),
        ],
        strict=True,
    ):
        common(ax)
        ax.axvspan(carry[0], carry[-1], color="#edf6f7", zorder=0)
        ax.set(xlim=(27, t[-1]), ylim=(-limit * 0.025, limit), yticks=ticks)
        ax.fill_between(t, y, alpha=0.09, color=color)
        ax.plot(t, y, color=color, linewidth=1.9)
        ax.text(-0.084, 0.5, label, transform=ax.transAxes, color=INK, ha="right", va="center", fontsize=11.8)
    axes[0].text(
        (carry[0] + carry[-1]) / 2, 5.7, "底盘运输期间，双指持续夹持", ha="center", color=TEAL, fontsize=12
    )
    axes[2].set_xticks([28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68, 72])
    axes[2].set_xlabel("仿真时间 / s", labelpad=9, color=DARK, fontsize=11)
    fig.savefig(HERE / "contact.png", dpi=155, facecolor="white")
    plt.close(fig)


def benchmark():
    data = json.loads((HERE.parent / "embodied" / "comparison.json").read_text())
    series = {}
    for row in data["runs"]:
        assert row["status"] == "arrived"
        series.setdefault(row["trial"], {})[row["policy"]] = row["error_m"] * 1000
    fig, ax = plt.subplots(figsize=(12, 4.8))
    fig.subplots_adjust(left=0.083, right=0.96, top=0.715, bottom=0.18)
    fig.text(0.046, 0.875, "相同起点与朝向下，底盘离停靠点还有多远？", fontsize=19, color=INK, weight="bold")
    fig.text(
        0.047,
        0.774,
        "24 组配对试验    /    每条连线代表同一任务    /    单位为毫米",
        fontsize=11.2,
        color=DARK,
    )
    common(ax)
    for index, pair in series.items():
        ax.plot([index + 1] * 2, [pair["classic"], pair["ppo"]], linewidth=1.7, color="#b5c7d1")
    for policy, color, mark, label, y in [
        ("classic", NAVY, "o", "比例控制", 0.88),
        ("ppo", TEAL, "D", "PPO 策略", 0.787),
    ]:
        avg = data["summary"][policy]["mean_error_m"] * 1000
        fig.text(0.747, y, label + f"    均值 {avg:.2f} mm", fontsize=12, color=color, weight="bold")
        ax.scatter(
            [k + 1 for k in series],
            [v[policy] for v in series.values()],
            color=color,
            marker=mark,
            s=43,
            zorder=4,
        )
        ax.axhline(avg, color=color, alpha=0.6, ls=(0, (4, 4)), lw=1.1)
    ax.set(
        xlim=(0.25, len(series) + 0.75),
        ylim=(-0.4, 28),
        yticks=[0, 5, 10, 15, 20, 25],
        xticks=list(range(1, len(series) + 1)),
    )
    ax.set_xlabel("配对试验编号", color=DARK, fontsize=11, labelpad=9)
    fig.savefig(HERE / "parking.png", dpi=155, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--font", type=Path, default=Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
    )
    font = parser.parse_args().font
    fontManager.addfont(str(font))
    plt.rcParams["font.family"] = FontProperties(fname=font).get_name()
    contacts()
    benchmark()

"""Generate the Chinese protection plots from ngspice tables. Requires matplotlib."""

import csv
import json
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import font_manager
from matplotlib import pyplot as plt

here = Path(__file__).resolve().parent
font = os.environ.get("HM_FONT")
if font:
    font_manager.fontManager.addfont(font)
    family = font_manager.FontProperties(fname=font).get_name()
else:
    family = "Noto Sans CJK SC"
ink, pale, wheel, finger, red = "#19384c", "#536e80", "#007b74", "#2856ad", "#ac471e"
plt.rcParams.update(
    {
        "font.family": family,
        "axes.unicode_minus": False,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#afc3ce",
        "axes.labelcolor": pale,
        "xtick.color": pale,
        "ytick.color": pale,
        "text.color": ink,
        "font.size": 10,
    }
)


def data(name):
    with (here / (name + ".csv")).open() as f:
        reader = csv.reader(f)
        next(reader)
        return list(zip(*[list(map(float, row)) for row in reader]))


c, s, d = [data(key) for key in ("current", "stop", "discharge")]
report = json.loads((here / "results.json").read_text())
fig, axes = plt.subplots(2, 2, figsize=(13.2, 8.4))
fig.subplots_adjust(
    left=0.073, bottom=0.132, right=0.967, top=0.815, wspace=0.24, hspace=0.60
)
fig.text(0.046, 0.936, "HM-DRV4     /     过载检测与急停断电", size=21, color=ink)
fig.text(
    0.96,
    0.94,
    "HomeMate    ·    A0      /      ngspice  44.2",
    ha="right",
    color=wheel,
    size=12,
)
fig.text(
    0.046,
    0.891,
    "四个独立输入工况。上排采用理想电流镜连续采样，下排分别考察线圈电流和母线余压。",
    size=11,
    color=pale,
)
for a in axes.flat:
    a.grid(axis="y", color="#dfebef", lw=0.85)
    a.set_axisbelow(True)
    a.tick_params(length=3)
for i, (name, title, colors) in enumerate(
    [
        ("wheel", "01    轮电机    /    2.00 A 短脉冲与 1.80 A 持续输入", wheel),
        ("finger", "02    夹爪电机    /    0.44 A 短脉冲与 0.40 A 持续输入", finger),
    ]
):
    a = axes[0, i]
    t = [x * 1e3 - 10 for x in c[0]]
    a.set_title(title, loc="left", size=12, pad=12)
    a.axvspan(0, 20, color="#eef4f6")
    a.plot(t, c[1 + 2 * i], ls="--", lw=2, c=colors, label="20 ms 后退回轻载")
    a.plot(t, c[2 + 2 * i], lw=2.4, c=colors, label="持续过载")
    th = report["vth_V"]
    a.axhline(th, color=red, lw=1, ls="--")
    a.text(174, th - 0.13, "1.031 V", color=red, ha="right")
    trip = report[name]["spice_threshold_ms"]
    a.scatter([trip], [th], color=red, zorder=4, s=35)
    a.annotate(
        f"{trip:.2f} ms",
        (trip, th),
        xytext=(trip - 39, 1.30),
        color=red,
        arrowprops={"arrowstyle": "-", "color": red},
    )
    a.legend(loc="lower right", ncol=2, frameon=False, fontsize=9)
    a.set(
        xlim=(0, 180),
        ylim=(0, 1.57),
        xlabel="电流阶跃后的时间（ms）",
        ylabel="滤波输出（V）",
    )
a = axes[1, 0]
a.set_title("03    断开常闭回路    /    假设 Q1 持续导通", loc="left", size=12, pad=12)
a.plot(
    [t * 1e3 - 10 for t in s[0]],
    [(i + j) * 1e3 for i, j in zip(s[4], s[5])],
    color=wheel,
    lw=2.4,
)
a.axvline(0, color=red, ls="--", lw=1)
a.text(0.3, 31, "J3 断开", color=red)
a.text(4.1, 22, "每只线圈 1.44 kΩ\n电感假设为 2 H", color=pale)
a.set(
    xlim=(-2, 10),
    ylim=(-1, 37),
    xlabel="相对断开时刻（ms）",
    ylabel="两只线圈总电流（mA）",
)
a = axes[1, 1]
a.set_title("04    触点分断后    /    仅考虑泄放电阻", loc="left", size=12, pad=12)
a.axhline(5, ls="--", color=red, lw=1)
for ix, (key, color) in enumerate([("wheel", wheel), ("finger", finger)]):
    a.plot(d[0], d[1 + ix], lw=2.4, color=color, label=["24 V 母线", "12 V 母线"][ix])
    t = report[key]["decay_to_5V_ms"] / 1000
    a.scatter([t], [5], color=color, s=35, zorder=4)
    a.text(t + 0.03, 6.3, f"{t:.3f} s", color=color)
a.set(
    xlim=(0, 2), ylim=(-0.5, 26), xlabel="触点分断后的时间（s）", ylabel="母线电压（V）"
)
a.legend(loc="upper right", frameon=False)
fig.text(
    0.046,
    0.033,
    "仿真假设不含开关波形、机械触点延时或电机回馈。曲线仅用于评估电路参数，整机停机距离需实测。",
    size=10,
    color=pale,
)
fig.savefig(here.parent / "views/protection.png", dpi=170)

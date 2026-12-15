"""Plot the C-in-the-loop data. Requires matplotlib and a Chinese font."""

from pathlib import Path
import os
import matplotlib

matplotlib.use("Agg")
from matplotlib import font_manager, pyplot as plt
from matplotlib.lines import Line2D
import numpy as np

here = Path(__file__).resolve().parent
if custom := os.environ.get("HM_FONT"):
    font_manager.fontManager.addfont(custom)
    family = font_manager.FontProperties(fname=custom).get_name()
else:
    family = "Noto Sans CJK SC"
plt.rcParams.update(
    {"font.family": family, "axes.unicode_minus": False, "font.size": 10.5}
)
data = np.genfromtxt(here / "trace.csv", names=True, delimiter=",")
t = data["time_s"]
ink, grey, green, blue = "#112F40", "#536979", "#008376", "#506789"
fig, axes = plt.subplots(2, 2, figsize=(13.3, 7.5))
fig.subplots_adjust(
    left=0.068, right=0.973, wspace=0.21, bottom=0.14, top=0.772, hspace=0.56
)
fig.text(
    0.035,
    0.935,
    "HomeMate     /     HM-H743    ·    A0",
    fontsize=12,
    color=green,
    weight="bold",
)
fig.text(0.035, 0.862, "底盘速度跟踪与双指同步", fontsize=23, color=ink, weight="bold")
fig.text(
    0.965,
    0.934,
    "200 Hz 控制环    /    50 Hz 指令    /    1,701 个采样点",
    ha="right",
    fontsize=10.5,
    color=grey,
)
fig.legend(
    [
        Line2D([0], [0], lw=1.9, color=blue, ls="--"),
        Line2D([0], [0], lw=2.4, color=green),
    ],
    ["指令", "模型响应"],
    loc="upper right",
    bbox_to_anchor=(0.976, 0.907),
    frameon=False,
    ncol=2,
)
series = [
    ("线速度  (mm/s)", "cmd_mm_s", "speed_mm_s", [-38, 390], [0, 100, 200, 300]),
    ("角速度  (rad/s)", "cmd_rad_s", "yaw_rad_s", [-0.55, 0.91], [-0.4, 0, 0.4, 0.8]),
    ("双指开口  (mm)", "cmd_gap_mm", "gap_mm", [105, 129], [108, 114, 120, 126]),
    ("左指行程 − 右指行程  (mm)", None, "skew_mm", [-0.038, 0.038], [-0.03, 0, 0.03]),
]
for index, (ax, (title, cmd, obs, limits, ticks)) in enumerate(zip(axes.flat, series)):
    ax.set_title(title, loc="left", color=ink, pad=9, fontsize=12.5)
    ax.set(xlim=(0, 8.5), ylim=limits, yticks=ticks, xticks=np.arange(9))
    ax.tick_params(length=0, pad=7, colors=grey)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.grid(axis="y", color="#d8e1e5", lw=0.7)
    ax.set_axisbelow(True)
    if index < 2:
        ax.axvspan(1.4, 1.9, color="#FBEAD2", zorder=0)
    if cmd:
        ax.plot(t, data[cmd], lw=1.7, color=blue, ls="--", drawstyle="steps-post")
    else:
        ax.axhline(0, c=blue, lw=1.1, ls="--")
    ax.plot(t, data[obs], lw=1.95, color=green)
    ax.text(
        0.998,
        -0.137,
        "时间 (s)",
        transform=ax.transAxes,
        color=grey,
        ha="right",
        va="top",
        fontsize=9,
    )
    if index == 0:
        ax.text(
            1.65,
            352,
            "右轮增益下降",
            color="#92500b",
            ha="center",
            va="center",
            fontsize=9,
        )
    if index == 3:
        ax.text(
            0.98,
            0.85,
            f"峰值 {max(abs(data[obs])):.3f} mm",
            ha="right",
            transform=ax.transAxes,
            color=ink,
        )
    assert min(data[obs]) > limits[0] and max(data[obs]) < limits[1]
fig.text(
    0.035,
    0.034,
    "C 控制器与一阶电机模型闭环仿真，结果未经实机标定。浅橙区域表示右轮增益在 1.4–1.9 s 乘以 0.68。",
    fontsize=10.2,
    color=grey,
)
fig.savefig(here.parent / "views" / "control.png", facecolor="white", dpi=165)

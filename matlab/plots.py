"""Turn the MATLAB CSV records into Chinese figures and a printable report."""

import argparse
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

from homemate.fea.charts import BLUE, GOLD, GRAY, NAVY, TEAL, fonts

PALETTE = [BLUE, TEAL, GOLD, "#8b53aa", "#bc3964", "#486032"]
METHODS = ["PID", "LQR", "MPC"]
GRID = "#d7e1e9"
BG = "#f5f8fb"


def read(folder, name):
    return np.loadtxt(folder / (name + ".csv"), delimiter=",", skiprows=1)


def page(n, title, subtitle, foot):
    fig = plt.figure(figsize=(13.6, 7.65), facecolor=BG)
    fig.text(
        0.05, 0.933, "HOMEMATE     /     S4R     +     MATLAB", color=TEAL, weight="bold", size=12
    )
    fig.text(0.953, 0.933, f"{n:02}    /    05", ha="right", color=GRAY, size=11)
    fig.text(0.048, 0.852, title, size=23, weight="bold", color=NAVY)
    fig.text(0.05, 0.793, subtitle, size=12, color=GRAY)
    fig.add_artist(plt.Line2D([0.05, 0.953], [0.76, 0.76], color=GRID))
    fig.add_artist(plt.Line2D([0.05, 0.953], [0.095, 0.095], color=GRID))
    fig.text(0.05, 0.042, foot, size=11, color=GRAY)
    return fig


def axes(fig, box, title):
    x, y, _w, h = box
    fig.text(x, y + h + 0.029, title, size=12, weight="bold", color=NAVY)
    a = fig.add_axes(box, facecolor=BG)
    a.tick_params(length=0, colors=GRAY, labelsize=10, pad=6)
    a.spines[:].set_visible(False)
    a.grid(axis="y", color=GRID, linewidth=0.8)
    a.set_axisbelow(True)
    return a


def plot_time(ax, lo=0, hi=10.8, disturb=False):
    ax.set_xlim(lo, hi)
    if lo == 0:
        ax.set_xticks(np.arange(7) * 1.8)
    if disturb:
        ax.axvspan(4.45, 4.70, color="#f9deb8", alpha=0.84)
    ax.set_xlabel("时间  /  s", size=10, color=GRAY)


def workspace(folder):
    w = read(folder, "workspace")
    s = read(folder, "singularity")
    n = (w[:, 4] < 0.01).sum()
    j = np.argmin(s[:, 4])
    fig = page(
        1,
        "六轴工作空间与腕部奇异位形",
        f"在关节限位内取 {len(w):,} 个 Halton 样本，{n:,} 个样本的逆条件数低于 0.01，占 {n / len(w):.1%}。",
        f"左图保留了 {(w[:, 2] < 0).sum():,} 个低于地面的样本，未做碰撞筛选。右图固定其余五轴为持杯姿态，雅可比的平移行除以 0.66 m。",
    )
    a = axes(fig, [0.085, 0.228, 0.39, 0.43], "末端高度  /  m")
    order = np.argsort(-w[:, 4])
    m = a.scatter(
        np.hypot(w[order, 0], w[order, 1]),
        w[order, 2],
        c=w[order, 4],
        s=3,
        cmap="viridis",
        rasterized=True,
        linewidths=0,
    )
    a.axhline(0, ls="--", color=NAVY, lw=1)
    a.set_xlim(0, 0.84)
    a.set_xlabel("距底座中心轴的水平距离  /  m", color=GRAY)
    cb = fig.colorbar(m, cax=fig.add_axes([0.278, 0.717, 0.186, 0.013]), orientation="horizontal")
    cb.outline.set_visible(False)
    cb.ax.tick_params(length=0, colors=GRAY, labelsize=8)
    fig.text(0.216, 0.708, "逆条件数", color=GRAY, size=10)
    b = axes(fig, [0.565, 0.228, 0.385, 0.43], "雅可比最小奇异值")
    b.plot(np.rad2deg(s[:, 0]), s[:, 4], color=BLUE, lw=2.6)
    b.scatter(np.rad2deg(s[j, 0]), s[j, 4], s=70, c=GOLD, zorder=5)
    b.annotate(
        f"J5 = {np.rad2deg(s[j, 0]):.0f}°\n最小奇异值接近零",
        (np.rad2deg(s[j, 0]), s[j, 4]),
        xytext=(-69, 0.041),
        arrowprops={"arrowstyle": "->", "color": GOLD},
        color=GOLD,
        fontsize=12,
    )
    b.set_xlabel("腕部俯仰角 J5  /  °", color=GRAY)
    b.set_xlim(-110, 12)
    return fig


def dynamics(folder):
    ref = read(folder, "inverse_3")
    tau = np.abs(ref[:, 19:25]).max(axis=0)
    fig = page(
        2,
        "同一条轨迹，六个关节的驱动需求",
        f"负载为 0.40 kg。肩轴 J2 的逆动力学力矩峰值为 {tau[1]:.2f} N·m，肘轴 J3 为 {tau[2]:.2f} N·m。",
        "三段五次多项式各 3.6 s。左图为跟踪参考轨迹所需的力矩，包含重力、惯性、速度耦合与黏性阻尼，未叠加外部扰动。",
    )
    specs = [(19, "关节力矩  /  N·m"), (7, "关节角速度  /  rad/s"), (13, "关节角加速度  /  rad/s²")]
    for i, (col, title) in enumerate(specs):
        a = axes(fig, [0.079 + 0.307 * i, 0.255, 0.256, 0.38], title)
        for j, c in enumerate(PALETTE):
            a.plot(ref[:, 0], ref[:, col + j], lw=1.9, color=c, label=f"J{j + 1}")
        plot_time(a)
        a.set_xticks([0, 3.6, 7.2, 10.8])
        if i == 0:
            a.legend(ncol=6, frameon=False, loc="center", bbox_to_anchor=(1.66, 1.25), fontsize=11)
    return fig


def servo(folder):
    ref = read(folder, "inverse_3")
    tr = read(folder, "PID_3")
    t = tr[:, 0]
    ix = (t >= 4.32) & (t <= 5.38)
    fig = page(
        3,
        "肩轴受扰时，三环伺服如何响应",
        "PID 串级控制，0.40 kg 负载。蓝色实线为仿真值，深色虚线为环路参考值。橙色区间施加 −5.5 N·m 外力矩。",
        "位置和速度环每 5 ms 更新。电流环每 0.5 ms 更新，曲线显示每个外环周期末的电流。电气参数为建模假设，需在实机上标定。",
    )
    specs = [
        ("J2 位置  /  °", np.rad2deg(ref[:, 2]), np.rad2deg(tr[:, 2])),
        ("J2 速度  /  rad/s", tr[:, 38], tr[:, 8]),
        ("J2 电流  /  A", tr[:, 20], tr[:, 26]),
        ("末端位置误差  /  mm", None, tr[:, -1]),
    ]
    for k, (title, goal, y) in enumerate(specs):
        a = axes(fig, [0.092 + 0.472 * (k % 2), 0.516 - 0.327 * (k // 2), 0.38, 0.16], title)
        a.plot(t[ix], y[ix], lw=2.6, color=GOLD if goal is None else BLUE)
        if goal is not None:
            a.plot(t[ix], goal[ix], lw=1.3, ls="--", color=NAVY)
        else:
            i = np.argmax(y)
            a.scatter(t[i], y[i], c=GOLD, s=40, zorder=4)
            a.text(t[i] + 0.04, y[i] - 0.5, f"{y[i]:.2f} mm", color=GOLD)
        plot_time(a, 4.32, 5.38, True)
    return fig


def bars(a, d, top):
    x = np.arange(3)
    for k, name in enumerate(METHODS):
        rect = a.bar(x + (k - 1) * 0.26, d[k::3, 2], width=0.235, color=PALETTE[k], label=name)
        a.bar_label(rect, fmt="%.2f", fontsize=9, padding=4, color=NAVY)
    a.set_xticks(x, ["空载", "160 g", "400 g"])
    a.set_ylim(0, top)


def comparison(folder):
    d = read(folder, "metrics")
    matched = read(folder, "matched")
    fig = page(
        4,
        "负载估计会改变控制器的排名",
        f"固定 200 g 前馈时，空载 PID 的末端均方根误差为 {d[0, 2]:.2f} mm。按实际负载重算前馈后，误差降至 {matched[0, 2]:.2f} mm。",
        "两图纵轴尺度相同。三种控制器使用相同轨迹、限幅和肩轴扰动。每根柱代表一次 10.8 s 的确定性仿真，数值越低越好。",
    )
    a = axes(fig, [0.08, 0.211, 0.385, 0.425], "固定前馈负载  ·  末端 RMS  /  mm")
    b = axes(fig, [0.565, 0.211, 0.385, 0.425], "匹配实际负载  ·  末端 RMS  /  mm")
    top = np.ceil(max(d[:, 2].max(), matched[:, 2].max()) + 1)
    bars(a, d, top)
    bars(b, matched, top)
    a.legend(frameon=False, ncol=3, loc="center", bbox_to_anchor=(1.09, 1.19))
    return fig


def pulse(folder):
    d = read(folder, "metrics")
    fig = page(
        5,
        "平均误差与峰值误差，哪项更重要",
        f"400 g 负载、固定前馈下，PID 的全程 RMS 最小（{d[6, 2]:.3f} mm），LQR 的峰值最小（{d[7, 3]:.3f} mm）。",
        "橙色区间为肩轴扰动。负载低估带来的补偿偏差与这次扰动部分抵消。比较只对应本轨迹、这组增益和这一方向的扰动。",
    )
    for j, (lo, hi, title) in enumerate(
        [(0, 10.8, "全程末端位置误差  /  mm"), (4.35, 5.45, "扰动与恢复阶段  /  mm")]
    ):
        a = axes(fig, [0.08 + 0.485 * j, 0.235, 0.385, 0.395], title)
        plot_time(a, lo, hi, True)
        for k, name in enumerate(METHODS):
            tr = read(folder, name + "_3")
            a.plot(tr[:, 0], tr[:, -1], lw=2.1, color=PALETTE[k], label=name)
        if j == 0:
            a.legend(ncol=3, frameon=False, loc="center", bbox_to_anchor=(1.09, 1.22))
        a.set_ylim(0, 10)
    return fig


def render(source, target):
    target.mkdir(exist_ok=True, parents=True)
    fonts()
    plt.rcParams["pdf.fonttype"] = 3
    with PdfPages(
        target / "HomeMate-MATLAB.pdf", metadata={"Title": "HomeMate 六轴建模与伺服控制"}
    ) as pdf:
        for plot in (workspace, dynamics, servo, comparison, pulse):
            fig = plot(source)
            fig.savefig(target / (plot.__name__ + ".png"), dpi=150)
            pdf.savefig(fig, dpi=200)
            plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("target", type=Path)
    args = p.parse_args()
    render(args.source, args.target)

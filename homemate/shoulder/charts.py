"""Chinese comparison plates from STEP hidden-line projections and solved fields."""

import cadquery as cq
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.collections import LineCollection
from matplotlib.patches import Arc, Circle, Wedge

from ..cad.projection import project
from ..cad.revb.common import pcd
from ..fea.charts import BACKGROUND, BLUE, GRAY, MAP, NAVY, TEAL, fonts, plt
from ..fea.view import render
from .interface import FACES

LABELS = {"B": "原肩座   Rev B", "S4R": "圆角双筋   S4R"}


def page(number, title, note):
    fig = plt.figure(figsize=(13.2, 8.3), facecolor=BACKGROUND)
    fig.text(
        0.044,
        0.937,
        "HOMEMATE    /    L01     ·     肩座结构评审",
        color=TEAL,
        fontsize=11,
        weight="bold",
    )
    fig.text(0.955, 0.937, f"{number:02d}    /    05", color=GRAY, fontsize=11, ha="right")
    fig.text(0.042, 0.865, title, size=23, color=NAVY, weight="bold")
    fig.text(0.044, 0.811, note, size=12, color=GRAY)
    fig.add_artist(plt.Line2D([0.044, 0.956], [0.778, 0.778], color="#c4d4df", lw=1))
    return fig


def heading(fig, i, name, caption):
    x = 0.268 + 0.466 * i
    fig.text(x, 0.722, LABELS[name], color=(BLUE, TEAL)[i], ha="center", fontsize=16, weight="bold")
    fig.text(x, 0.68, caption, color=NAVY, ha="center", size=12.8)


def bar(fig, limit, unit):
    ax = fig.add_axes([0.304, 0.119, 0.392, 0.018])
    ax.imshow(np.linspace(0, 1, 256)[None, :], aspect="auto", extent=(0, limit, 0, 1), cmap=MAP)
    ax.set_yticks([])
    ax.set_xticks(np.linspace(0, limit, 6))
    ax.spines[:].set_visible(False)
    ax.tick_params(axis="x", length=2, labelsize=10, colors=GRAY)
    fig.text(0.71, 0.117, unit, color=GRAY, size=10)


def geometry(out, models):
    fig = page(
        1,
        "在底脚和横板间增加两片 4 mm 侧筋",
        "7075-T651 铝合金     /     保留肩轴高度、两组法兰安装面和 18 个螺钉孔位     /     尺寸单位 mm",
    )
    for i, (name, m) in enumerate(models.items()):
        heading(fig, i, name, f"单件估重   {m['mass_g']:.2f} g")
        s = cq.importers.importStep(str(out / f"L01-{name}.step")).val()
        ax = fig.add_axes([0.04 + i * 0.466, 0.158, 0.452, 0.49])
        lines = []
        view = ((1.35, -1.6, 0.83), (1.6, 1.35, 0))
        for kind, *args in project([s], view):
            if kind == "line":
                lines.append(args)
            elif kind == "circle":
                ax.add_patch(Circle(args[0], args[1], ec=NAVY, fill=False, lw=0.8))
            else:
                center, radius, start, end = args
                ax.add_patch(
                    Arc(
                        center, 2 * radius, 2 * radius, theta1=start, theta2=end, color=NAVY, lw=0.8
                    )
                )
        ax.add_collection(LineCollection(lines, colors=NAVY, linewidths=0.8))
        ax.autoscale()
        # Project the actual flat side of the right web and its dimension leader.
        normal, right = [np.array(v) / np.linalg.norm(v) for v in view]
        basis = np.stack([right, np.cross(normal, right)])
        if i:
            web = np.array([[32, y, z] for y, z in [(-6, -82), (29, -82), (29, -60), (-6, -60)]])
            ax.fill(*(basis @ web.T), color=TEAL, alpha=0.28, edgecolor="none")
            anchor = basis @ [32, 11.5, -71]
            text, target, color = "侧筋  4 × 35 × 22", (52, -28), TEAL
        else:
            anchor = basis @ [32, 34, -71]
            text, target, color = "原立板  10 mm", (55, -28), BLUE
        ax.scatter(*anchor, color=color, s=17, zorder=4)
        ax.annotate(
            text,
            anchor,
            xytext=target,
            ha="left",
            va="bottom",
            color=color,
            fontsize=11.5,
            weight="bold",
            arrowprops={
                "arrowstyle": "-",
                "lw": 1,
                "color": color,
                "connectionstyle": "angle,angleA=0,angleB=62",
            },
        )
        ax.set_aspect("equal")
        ax.axis("off")
        fig.text(
            0.268 + 0.466 * i,
            0.112,
            ("底脚与横板由后立板连接", "两侧增设加强筋，筋端 R2.5、内侧 R1.5")[i],
            ha="center",
            color=(BLUE, TEAL)[i],
            fontsize=13,
            weight="bold",
        )
    fig.text(
        0.5,
        0.043,
        "由两版 STEP 实体投影。S4R 还在横板下方、底脚和环座背侧分别增加 R3、R2、R3 过渡。",
        ha="center",
        color=GRAY,
        fontsize=11,
    )
    return fig


def contours(grids, models, mode):
    if mode == "motion":
        fig = page(
            2,
            "近水平伸臂时的肩座位移",
            "相对预紧完成状态     /     载杯 0.40 kg，重力乘 1.30     /     变形放大 30 倍，灰线表示原形",
        )
        limit, unit, scale, field = 0.45, "mm", 30, ""
        foot = "两图共用色标。肩轴中心取 J2 壳体刚体参考点，节点峰值取肩座全体节点，两者均未乘显示放大倍数。"
    elif mode == "stress":
        fig = page(
            3,
            "工作载荷引起的等效应力增量",
            "先从伸臂应力张量中扣除预紧张量，再计算 von Mises 应力     /     图中按单元中心值着色",
        )
        limit, unit, scale, field = 30, "MPa", 0, "VM_increment_MPa"
        foot = "色标在 30 MPa 截断。P99 按体积加权，含预紧峰值取全部积分点。两版的螺钉头下仍有局部高应力。"
    else:
        fig = page(
            5,
            "三种往返循环的疲劳应力幅",
            "逐积分点计算 Goodman 修正应力幅，各单元显示三种工况、四个积分点中的最大值     /     含预紧平均应力",
        )
        limit, unit, scale, field = 35, "MPa", 0, "Goodman_max_MPa"
        foot = "假设 100 万次往返，上提、伸臂、倾斜占 80%、15%、5%。曲线来自相近材料且涉及外推，仅用于相对筛选。"
    for i, (name, m) in enumerate(models.items()):
        c = m["cases"]["REACH"]
        if mode == "motion":
            caption = f"肩轴中心   {c['axis_mm']:.4f} mm     /     节点峰值   {c['max_mm']:.4f} mm"
        elif mode == "stress":
            caption = f"增量 P99   {c['increment_p99_MPa']:.2f} MPa     /     含预紧峰值   {c['total_peak_MPa']:.1f} MPa"
        else:
            f = m["fatigue"]
            caption = f"最大修正幅   {f['goodman_MPa']:.2f} MPa     /     参考幅占比   {f['utilization']:.1%}"
        heading(fig, i, name, caption)
        ax = fig.add_axes([0.03 + 0.466 * i, 0.16, 0.476, 0.505])
        ax.imshow(render(grids[name], "L01", scale, limit, cell_field=field))
        ax.axis("off")
    bar(fig, limit, unit)
    fig.text(0.5, 0.026, foot, ha="center", size=11, color=GRAY)
    return fig


def contact(fields, models):
    fig = page(
        4,
        "预紧后伸臂时的法兰压力",
        "扇区颜色表示平均法向压力     /     灰色为分离区，白孔为无接触区域，黑点表示切向力达到摩擦限值",
    )
    for i, (name, m) in enumerate(models.items()):
        f = fields[name]
        c = m["cases"]["REACH"]
        heading(fig, i, name, "J1 底部法兰                         J2 肩轴法兰")
        for j, face in enumerate(FACES):
            x = 0.05 + 0.466 * i + 0.22 * j
            ax = fig.add_axes([x, 0.312, 0.216, 0.345])
            ax.set_aspect("equal")
            ax.axis("off")
            width = (face.outer - face.inner) / face.bands
            delta = 360 / face.sectors
            for k, row in enumerate(f["REACH_contact"][f["side"] == j]):
                band, sector = divmod(k, face.sectors)
                radius = face.inner + (band + 1) * width
                a = sector * delta
                p, _, _, opened, limit = row
                color = "#cfdae3" if opened else MAP(min(1.0, p / 50))
                ax.add_patch(
                    Wedge(
                        (0, 0),
                        radius,
                        a - delta / 2,
                        a + delta / 2,
                        width=width,
                        facecolor=color,
                        edgecolor=BACKGROUND,
                        lw=0.48,
                    )
                )
                if limit:
                    angle = np.radians(a + 0.31 * delta)
                    marker_r = radius - width * (0.18 if band == face.bands - 1 else 0.5)
                    ax.plot(
                        marker_r * np.cos(angle),
                        marker_r * np.sin(angle),
                        marker="o",
                        ms=2.7,
                        color="#141e2b",
                    )
            for center in face.sites + (pcd(80, 12, 10) if j else []):
                ax.add_patch(Circle(center, (2.75, 1.7)[j], color="white"))
            extent = face.outer * 1.04
            ax.set(xlim=(-extent, extent), ylim=(-extent, extent))
            item = c[face.group]
            fig.text(
                x + 0.108,
                0.27,
                f"峰值   {item['pressure_MPa']:.1f} MPa",
                ha="center",
                color=NAVY,
                size=12.5,
                weight="bold",
            )
            fig.text(
                x + 0.108,
                0.222,
                f"分离面积   {item['open_fraction']:.1%}",
                ha="center",
                color=GRAY,
                size=11.5,
            )
    bar(fig, 50, "MPa")
    fig.text(
        0.5,
        0.026,
        "每面 72 个分区，面积按有效接触环计算。两种法兰独立缩放，局部达到摩擦限值不能直接判定整个接头滑移。",
        ha="center",
        size=11,
        color=GRAY,
    )
    return fig


def report(out, font, grids, fields, models):
    fonts(font)
    with PdfPages(
        out / "L01-review.pdf", metadata={"Title": "HomeMate L01 肩座优化与有限元对比"}
    ) as pdf:
        for name in ("geometry", "motion", "stress", "contact", "fatigue"):
            if name == "geometry":
                fig = geometry(out, models)
            elif name == "contact":
                fig = contact(fields, models)
            else:
                fig = contours(grids, models, name)
            fig.savefig(out / f"{name}.png", dpi=155)
            pdf.savefig(fig, dpi=155)
            plt.close(fig)

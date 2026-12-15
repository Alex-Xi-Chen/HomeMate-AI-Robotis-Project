"""Produce a compact Chinese engineering report with traceable units and load cases."""

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from ..cad.sheet import register_fonts
from .charts import GRAY, LABEL, NAVY, TEAL, selected

WIDTH, HEIGHT = A4
MARGIN = 38
BODY = WIDTH - 2 * MARGIN
DETAILS = {
    "B04": ("底法兰 8 孔", "J1 安装环 4 孔", "复核上安装环孔缘和检修窗附近的局部刚度。"),
    "L01": (
        "J1 输出盘 6 孔",
        "J2 安装座 12 孔",
        "优先复核底脚至立板的转角与螺钉座。应补入实际刀具圆角。",
    ),
    "L02": (
        "J2 输出盘 12 孔",
        "J3 安装座 12 孔",
        "检查大臂腹板至两端孔环的过渡，区分弯曲与孔边局部应力。",
    ),
    "L03": ("J3 输出盘 12 孔", "J4 安装环 4 孔", "重点检查避让电机形成的台阶、安装环和腹板交接处。"),
    "L04": (
        "J4 输出盘 6 孔",
        "J5 安装环 4 孔",
        "对比倾斜工况和持杯工况，复核滚转桥根部与安装孔间的余量。",
    ),
    "L05": (
        "J5 输出盘 6 孔",
        "J6 安装环 4 孔",
        "复核俯仰桥折角处。运动中的自碰和止挡冲击不在静力算例内。",
    ),
    "G11": (
        "滑座连接 4 孔",
        "右指胶垫背面",
        "紧固端开槽和螺钉孔邻近，应结合滑座柔度、胶层和实际接触斑复核。",
    ),
}


class Document:
    def __init__(self, path, font):
        self.canvas = Canvas(str(path), pagesize=A4)
        self.canvas.setTitle("HomeMate Rev B 移动机械臂有限元分析")
        self.canvas.setAuthor("HomeMate")
        self.font = register_fonts(font)

    def text(self, x, y, value, size=10, color=NAVY, width=BODY):
        value = str(value)
        size = min(size, size * width / max(0.01, stringWidth(value, self.font, size)))
        self.canvas.setFont(self.font, size)
        self.canvas.setFillColor(HexColor(color))
        self.canvas.drawString(x, HEIGHT - y, value)

    def start(self, heading, subtitle):
        c = self.canvas
        self.text(
            MARGIN,
            37,
            "HOMEMATE     /     REV B                                      结构分析     /     线弹性静力",
            10,
            TEAL,
        )
        self.text(WIDTH - 78, 37, f"{c.getPageNumber():02}   /   10", 9, GRAY)
        c.setStrokeColor(HexColor("#b5cbd6"))
        c.line(MARGIN, HEIGHT - 49, WIDTH - MARGIN, HEIGHT - 49)
        self.text(MARGIN, 84, heading, 22)
        self.text(MARGIN, 108, subtitle, 10, GRAY)
        c.line(MARGIN, 42, WIDTH - MARGIN, 42)
        self.text(
            MARGIN,
            819,
            "样机设计评审     /     计算结果取决于材料数据、安装约束和载荷假设。实物强度与寿命待验证。",
            9,
            GRAY,
        )

    def heading(self, y, label):
        self.text(MARGIN, y, label, 13, TEAL)

    def paragraph(self, y, lines):
        for i, line in enumerate(lines):
            self.text(MARGIN, y + 17 * i, line, 10)

    def image(self, path, top, ratio):
        h = BODY * ratio
        self.canvas.drawImage(str(path), MARGIN, HEIGHT - top - h, BODY, h)

    def table(self, y, widths, rows, height=22):
        for i, row in enumerate(rows):
            c = self.canvas
            c.setFillColor(HexColor(NAVY if not i else "#eef4f7" if i % 2 else "#f9fbfc"))
            c.rect(MARGIN, HEIGHT - y - height, BODY, height, fill=1, stroke=0)
            x = MARGIN
            for width, value in zip(widths, row, strict=True):
                column = BODY * width / sum(widths)
                self.text(
                    x + 7, y + height / 2 + 3.5, value, 9.3, "#ffffff" if i == 0 else NAVY, column - 12
                )
                x += column
            y += height


def report(folder, records, support, checks, font):
    doc = Document(folder / "HomeMate-FEA.pdf", font)
    doc.start(
        "移动机械臂有限元分析",
        "7 个结构件    /    26 组零件与工况组合    /    螺栓孔壁固支    /    另做肩座安装约束对照",
    )
    worst = max(records, key=lambda r: selected(r)["vm_peak_MPa"])
    worst_case = selected(worst)
    doc.heading(144, f"在本组载荷中，{worst['part']}的局部等效应力最高")
    doc.paragraph(
        168,
        [
            f"{LABEL[worst_case['case']]}时，{worst['code']} 的最大节点位移为 {worst_case['max_mm']:.4f} mm，积分点峰值为 {worst_case['vm_peak_MPa']:.2f} MPa。",
            "表中每行按该件最细网格的峰值应力选取工况。局部位移相对各自支承计算，不能直接相加为末端误差。",
        ],
    )
    rows = [["零件", "工况", "单元数", "位移 mm", "P99 MPa", "峰值 MPa"]]
    for r in records:
        m = r["meshes"][-1]
        v = selected(r)
        rows.append(
            [
                r["code"] + "  " + r["part"],
                LABEL[v["case"]],
                f"{m['elements']:,}",
                f"{v['max_mm']:.4f}",
                f"{v['vm_p99_MPa']:.2f}",
                f"{v['vm_peak_MPa']:.2f}",
            ]
        )
    doc.table(204, [110, 89, 78, 77, 78, 80], rows, 24)
    doc.image(folder / f"{worst['code']}.png", 420, 0.6)
    doc.paragraph(
        757,
        [
            "应力图显示未平滑的单元中心值，色标在体积 P99 截止。右图只放大变形几何。",
            "孔边和尖角的峰值对网格与接触假设敏感。请结合第 2、3 页的边界条件和收敛数据解读。",
        ],
    )
    doc.canvas.showPage()

    doc.start(
        "载荷、约束与材料",
        "按 Rev B 实体逐件切分受力路径    /    模型长度 mm，力 N，应力 MPa，力矩 N·mm",
    )
    doc.heading(141, "几何与离散")
    doc.paragraph(
        163,
        [
            "CadQuery 导出 STEP，保留螺栓孔、台阶和镂空。Gmsh 划分直边四面体，每条边加入一个中点自由节点。",
            "每个十节点单元以四个高斯点积分。scikit-fem 组装小应变弹性刚度，CHOLMOD 解约束后的稀疏方程。",
            "采用常温均匀各向同性材料参数，未计表面处理、方向性、残余应力及批次差异。",
        ],
    )
    doc.table(
        215,
        [130, 125, 128, 128],
        [
            ["零件", "材料", "弹性模量 MPa", "泊松比"],
            ["B04", "6061-T6", "68,900", "0.33"],
            ["L01 至 L05、G11", "7075-T651", "71,700", "0.33"],
        ],
    )
    doc.heading(316, "载荷如何传入零件")
    doc.paragraph(
        341,
        [
            "支筒与连杆按收纳、持杯、近水平伸臂和倾斜四个姿态计算。收纳空载，其余姿态含 0.40 kg 杯及内容物。",
            "零件自重按体积分布。下游总成包含电机、连接件、手爪与负载，按质量及重心换算到本件局部坐标。",
            "对上述重力统一乘以 1.30 作准静态筛查。该系数沿用轴承载荷估算，不含完整的多轴加减速历程。",
            "远端孔壁施加随位置线性变化的面力，使合力与合矩保持一致。近端安装孔壁的三个平移自由度固定。",
            "右夹指单独计算。单侧向外法向力 12 N，竖向分担半杯和一片胶垫的重量，并计入夹指自身质量。",
            "静止与上提分别取 0、1 m/s² 向上加速度。载荷作用在胶垫外侧中心，经背面平直区域传入夹指。",
        ],
    )
    base, alt = support["reference"], support["bonded"]
    doc.heading(472, "同一肩座、同一载荷，改变安装约束")
    doc.paragraph(
        497,
        [
            "取近水平伸臂工况，将 J1 六孔孔壁固支改为输出法兰贴合面完全粘结。两种边界分别计算。",
            f"端面取半径 7.75 至 26.25 mm 的环带，按三角面中心选取，扣孔后离散面积约 {support['fixed_area_mm2']:.1f} mm²。",
        ],
    )
    doc.table(
        536,
        [140, 120, 120, 130],
        [["边界假设", "位移 mm", "P99 MPa", "峰值 MPa"]]
        + [
            [name, f"{v['max_mm']:.5f}", f"{v['vm_p99_MPa']:.2f}", f"{v['vm_peak_MPa']:.2f}"]
            for name, v in (("孔壁固支", base), ("环面粘结", alt))
        ],
    )
    doc.paragraph(
        630,
        [
            f"切换支承后，最大位移改变 {100 * (alt['max_mm'] / base['max_mm'] - 1):+.1f}%，积分点峰值改变 {100 * (alt['vm_peak_MPa'] / base['vm_peak_MPa'] - 1):+.1f}%。",
            "两种理想约束都忽略了连接件柔度，不能视为实物响应的严格上下界。",
        ],
    )
    doc.heading(693, "实物验证前")
    doc.paragraph(
        718,
        [
            "应补入实测圆角、螺栓预紧和接触滑移，核对材料证明与可用许用值，实测满载位移和应变。",
            "本次未求解底板、轮轴及整臂接触装配，也未分析疲劳、屈曲、碰撞或跌落冲击。",
            "自碰、关节制动、驱动热负荷与抗倾覆能力仍需单独复核。",
        ],
    )
    doc.canvas.showPage()

    doc.start(
        "网格变化与独立复算",
        "各零件采用至少三档网格，肩座和滚转桥追加第四档。图表按各自的代表工况汇总。",
    )
    doc.image(folder / "convergence.png", 129, 6.4 / 12)
    doc.heading(438, "位移和局部峰值的收敛程度不同")
    differences = [
        max(
            abs(a[k] / b[k] - 1) * 100
            for r in records
            for a, b in zip(r["meshes"][-2]["results"], r["meshes"][-1]["results"], strict=True)
        )
        for k in ("max_mm", "vm_p99_MPa", "vm_peak_MPa")
    ]
    doc.paragraph(
        462,
        [
            f"遍历所有工况，最后两档网格间的最大变化分别为位移 {differences[0]:.2f}%、体积 P99 {differences[1]:.2f}%、积分点峰值 {differences[2]:.2f}%。",
            "P99 按单元体积累计，截取 99% 处的中心等效应力。该统计值用于比较分布，不替代局部强度校验。",
            "固定孔边缘和尖角可能出现应力奇异性。峰值用于定位待复核区域，不作为制造放行依据。",
        ],
    )
    doc.heading(550, "求解器交叉检查")
    if checks:
        rows = [["零件", "节点数", "积分点数", "位移最大差 mm", "单元峰值最大差 MPa"]]
        for c in checks:
            rows.append(
                [
                    c["code"],
                    f"{c['nodes']:,}",
                    f"{c['gauss_points']:,}",
                    f"{c['max_error_mm']:.3e}",
                    f"{c['max_cell_peak_error_MPa']:.3e}",
                ]
            )
        doc.table(570, [64, 80, 80, 128, 160], rows, 20)
        doc.paragraph(
            756,
            [
                "CalculiX 使用相同的 C3D10 网格、约束和等效节点力。比较各节点位移矢量及每个单元的积分点最大值。",
                "两套解法一致可核查离散方程的求解，但不验证现实安装刚度和载荷输入。",
            ],
        )
    else:
        doc.paragraph(577, ["本次未启用 CalculiX。如需逐节点复算，导出报告时添加 --ccx 和求解器路径。"])
    doc.canvas.showPage()

    for r in records:
        code = r["code"]
        near, far, note = DETAILS[code]
        m = r["meshes"][-1]
        chosen = selected(r)
        doc.start(
            f"{code}    {r['part']}",
            f"固支    {near}      /      载荷面    {far}      /      零件估重 {r['mass_kg'] * 1000:.1f} g",
        )
        doc.image(folder / f"{code}.png", 123, 0.6)
        doc.heading(462, "最细网格各工况")
        rows = [["工况", "外载质量 kg", "位移 mm", "P99 MPa", "峰值 MPa", "应变能 N·mm"]]
        for item in m["results"]:
            rows.append(
                [
                    LABEL[item["case"]],
                    f"{item['downstream_kg']:.4f}",
                    f"{item['max_mm']:.5f}",
                    f"{item['vm_p99_MPa']:.3f}",
                    f"{item['vm_peak_MPa']:.3f}",
                    f"{item['energy_Nmm']:.4f}",
                ]
            )
        doc.table(477, [115, 94, 78, 70, 71, 96], rows, 20)
        doc.heading(606, f"{LABEL[chosen['case']]}工况的网格加密记录")
        rows = [["目标 h / mm", "单元数", "体积偏差 %", "位移 mm", "P99 MPa", "峰值 MPa"]]
        for grid in r["meshes"]:
            v = next(item for item in grid["results"] if item["case"] == chosen["case"])
            rows.append(
                [
                    f"{grid['size_mm']:.2f}",
                    f"{grid['elements']:,}",
                    f"{grid['volume_error'] * 100:+.4f}",
                    f"{v['max_mm']:.5f}",
                    f"{v['vm_p99_MPa']:.3f}",
                    f"{v['vm_peak_MPa']:.3f}",
                ]
            )
        doc.table(620, [83, 80, 93, 85, 85, 84], rows, 20)
        coords = ", ".join(f"{x:.2f}" for x in chosen["peak_cell_center_mm"])
        doc.paragraph(752, [f"峰值所在单元中心的局部坐标为 ({coords}) mm。", note])
        doc.canvas.showPage()
    doc.canvas.save()

"""Model-space interface and machining sheets. Dimensions in mm, angles in degrees."""

from reportlab.pdfgen.canvas import Canvas

from ..assembly import box
from ..dwg import convert
from ..projection import FRONT, RIGHT, TOP, project
from ..sheet import Sheet, register_fonts
from .arm import AXES, cartridge, links
from .base import base, carrier, spindle, wheel
from .export import wheel_section
from .grip import hand

AXIAL = ((1, 0, 0), (0, 0, -1))
UNDER = ((0, 0, -1), (1, 0, 0))


class Drawing(Sheet):
    def _frame(self, number, title, chinese, source):
        s, w, h = self.s, self.width, self.height
        self.rect((11 * s, 11 * s), (w - 11 * s, h - 11 * s), "FRAME")
        self.line((11 * s, h - 41 * s), (w - 11 * s, h - 41 * s), "FRAME")
        self.line((11 * s, 44 * s), (w - 11 * s, 44 * s), "FRAME")
        self.text(20 * s, h - 31 * s, "HomeMate", 9, "HEADING")
        self.line((103 * s, h - 33 * s), (103 * s, h - 18 * s), "KEY")
        self.text(112 * s, h - 30 * s, title, 5.5, "KEY", zh=chinese + "    /    " + title)
        self.text(w - 20 * s, h - 30 * s, f"HM-B{number:02}    /    REV B", 5, "HEADING", "right")
        self.text(
            20 * s,
            30 * s,
            "PROTOTYPE   /   INTERFACE REVIEW",
            4.3,
            "HEADING",
            zh="样机设计    /    机械接口评审用    /    未批准投产",
        )
        self.text(
            20 * s,
            18 * s,
            "ISO 2768-1 m   /   20 C   /   Limits per HM-B-Spec",
            3.6,
            zh="未注线性尺寸 ISO 2768-1 m    /    20 °C    /    极限尺寸见 HM-B-Spec",
        )
        for a, b, c in [
            (224, "MODEL", source),
            (140, "SCALE", f"1 : {s}"),
            (94, "FORMAT", f"A{3 - s}   mm"),
            (49, "SHEET", f"{number} / 6"),
        ]:
            xx = w - a * s
            self.line((xx - 6 * s, 11 * s), (xx - 6 * s, 44 * s))
            self.text(xx, 32 * s, b, 3)
            self.text(xx, 19 * s, c, 4.3, "KEY")

    def notes(self, x, y, end, title, zh, rows, step=17):
        self.text(x, y, title, 4.8, "KEY", zh=zh + "   /   " + title)
        y -= 6 * self.s
        for en, cn in rows:
            self.line((x, y), (end, y))
            self.text(x, y - step * self.s * 0.68, en, 3.55, zh=cn)
            y -= step * self.s
        self.line((x, y), (end, y))

    def view(self, shapes, view, x, y):
        self.geometry(project(shapes, view), (x, y))


def deck(d):
    items = base()
    d.label(58, 1050, "A", "B01   /   TOP", "承力底板俯视")
    d.view([p.placed for p in items if p.code == "B01"], TOP, 340, 773)
    d.cross((340, 773), 214)
    d.circle((340, 773), 72, "AXIS")
    d.dim((143, 950), (537, 950), 1010)
    d.dim((143, 576), (143, 970), 83, "z")
    d.dim((169, 602), (511, 602), 535)
    d.dim((511, 602), (511, 944), 585, "z")
    d.leader((435, 869), (519, 884), 115, "CAM  D4.5", "相机座 Ø4.5")
    d.label(58, 480, "B", "FRONT   /   NO MAST", "底盘正视，省略相机杆")
    d.view(
        [p.placed for p in items if not p.code.startswith("C") and p.code != "B05" and p.group != "BC"],
        RIGHT,
        340,
        159,
    )
    d.line((115, 159), (565, 159), "AXIS")
    d.dim((143, 280), (143, 159), 84, "z")
    d.dim((537, 159), (393, 442.5), 594, "z")
    d.dim((186, 229), (494, 229), 120)
    d.notes(
        700,
        1045,
        1624,
        "01   /   B01   DATUM & PROFILE",
        "底板基准与外形",
        [
            (
                "6061-T6   394 x 394   t 10 +/-0.05   corners R20   /   XY origin at centre bore",
                "6061-T6 板 394 × 394，厚 10±0.05，外角 R20，坐标原点取中心孔。",
            ),
            (
                "A top face FLAT 0.15   /   B centre bore D68 +0.10/0   /   C front edge (+X)",
                "A 顶面平面度 0.15，B 中心孔 Ø68 至 Ø68.10，C 前边确定 +X 方向。",
            ),
            (
                "2 wheel pockets open on +/-Y   /   width 218   /   depth 65   /   R16",
                "两轮槽沿 ±Y 开口，槽宽 218，深 65，内角 R16。",
            ),
            (
                "Bottom face parallel to A 0.08   /   break edges 0.3 x 45 deg",
                "底面相对 A 平行度 0.08，普通锐边倒角 0.3 × 45°，安装面不得留毛刺。",
            ),
        ],
        22,
    )
    d.notes(
        700,
        802,
        1624,
        "02   /   B01   HOLE MAP",
        "底板通孔坐标",
        [
            (
                "4 x D6.6   X = +/-171   Y = +/-171   /   adjustable B02 feet",
                "4 × Ø6.6，X = ±171，Y = ±171，连接可调万向支腿 B02。",
            ),
            (
                "8 x D5.5   PCD 144   from +X 22.5 deg, every 45 deg   /   B04",
                "8 × Ø5.5，分度圆 Ø144，首孔自 +X 逆时针 22.5°，等分连接 B04。",
            ),
            (
                "4 x D3.4   X = +/-18   Y = +/-86.75   /   W03",
                "4 × Ø3.4，X = ±18，Y = ±86.75，连接 W03 电机板。",
            ),
            (
                "8 x D5.5   X = +/-18   Y = +/-108 and +/-122   /   W04",
                "8 × Ø5.5，X = ±18，Y = ±108、±122，连接 W04 轴承座。",
            ),
            (
                "1 x D4.5   X = +95   Y = +96   /   B05   /   hole position D0.10 A B C",
                "1 × Ø4.5，X = +95，Y = +96，连接 B05。以上孔位度 Ø0.10，基准 A、B、C。",
            ),
        ],
        22,
    )
    d.notes(
        700,
        520,
        1624,
        "03   /   B04   TURRET & SUPPORTS",
        "支筒与支承",
        [
            (
                "B04   D162 x 12 flange   8 x M5-6H thru PCD144   D122/110 stem",
                "B04 底法兰 Ø162 × 12，8 × M5-6H 通孔，分度圆 Ø144。筒身 Ø122 / 110。",
            ),
            (
                "J1 mounting face +162.50 +/-0.03 from A   /   parallel 0.03",
                "J1 固定端面高于底板顶面 162.50±0.03，与支筒底面平行度 0.03。",
            ),
            (
                "Install J1 from below before closing B01   /   see HM-B05",
                "封闭底板前从下方装入 J1。止口及螺钉见 HM-B05。",
            ),
            (
                "Tyres D140 x 38   /   rolling plane Z0   /   nominal track 308",
                "轮胎 Ø140 × 38，接地面 Z0，轮距 308，轮心高 70。",
            ),
            (
                "Foot height 111 +/-0.20   /   verify reactions at all six contact points",
                "支腿名义高 111±0.20。按轮胎压缩量调整支腿，实测六点支承反力。",
            ),
            (
                "Check traction and tip margin with battery and harness installed.",
                "加装电池、线束及控制器后复测驱动轮附着力与抗倾覆余量。",
            ),
        ],
        22,
    )


def wheel_layout(d):
    d.label(24, 359, "A", "WHEEL MODULE", "轮驱轴向剖视")
    d.view([p.solid for p in wheel_section()], AXIAL, 249, 267)
    d.line((52, 267), (251, 267), "AXIS")
    d.dim((76, 337), (114, 337), 354)
    d.dim((76, 197), (76, 337), 45, "z")
    d.dim((76, 197), (235.1, 257), 181)
    d.leader((123, 277), (159, 324), 99, "W06   2 x 6001", "W06   双轴承 6001")
    d.leader((165, 274), (188, 305), 70, "W03   t5.5", "W03   厚 5.5")
    d.leader((208, 273), (225, 241), 33, "W01", "W01")
    d.label(24, 161, "B", "W04   /   W03   /   W09", "轴承座、电机板与压盖")
    for code, x, r in [("W04", 72, 27), ("W03", 166, 15.5), ("W09", 253, 27)]:
        item = next(p for p in wheel() if p.code == code)
        d.view([item.solid], TOP, x, 103)
        d.cross((x, 103), 33)
        d.circle((x, 110 if code == "W03" else 103), r, "AXIS")
    d.dim((42, 77), (102, 77), 58)
    d.dim((42, 73), (42, 144), 27, "z")
    d.dim((140, 87), (192, 87), 58)
    d.dim((192, 87), (192, 144), 206, "z")
    d.dim((222, 103), (284, 103), 58)
    d.notes(
        307,
        355,
        571,
        "01   /   W01-W03",
        "电机板",
        [
            (
                "Pololu #4694   24 V   70:1   64 CPR   /   2 off",
                "Pololu #4694，24 V，70:1，64 CPR，整机 2 套。",
            ),
            (
                "W03   7075-T651   t5.50 +/-0.05   bore D12.24 +/-0.02",
                "W03 厚 5.50±0.05，7075-T651，通孔 Ø12.24±0.02。",
            ),
            (
                "6 x D3.4 on PCD31 centred 7 up from shaft, start 0 deg",
                "6 × Ø3.4，分度圆 Ø31，圆心比轴心高 7±0.03，起角 0°。",
            ),
            (
                "Top 2 x M3-6H depth 9   X +/-18   centred on thickness",
                "顶面 2 × M3-6H 深 9，X = ±18，板厚居中。",
            ),
            (
                "Motor M3 x 8   nominal engagement 2.5   max 3.0",
                "电机 M3 × 8，名义旋入 2.5，来件复测，严禁超过 3。",
            ),
        ],
    )
    d.notes(
        307,
        237,
        571,
        "02   /   W04-W09",
        "轴承座与压盖",
        [
            (
                "W04   60 x 71 x 31   R4   42CrMo4 QT   /   see HM-B03",
                "W04 外形 60 × 71 × 31，R4，42CrMo4 调质，剖面见 HM-B03。",
            ),
            (
                "Shaft 41 +/-0.02 below top   /   align W03 within 0.02",
                "轴心低于顶面 41±0.02，与 W03 装配等高差≤0.02。",
            ),
            (
                "Top 4 x M5-6H depth 12   X +/-18   Z 9,23 from rear",
                "顶面 4 × M5-6H 深 12，X = ±18，距内端 9、23。",
            ),
            ("W04   4 x M3-6H depth 8   PCD54 at 45 deg", "W04 外端 4 × M3-6H 深 8，分度圆 Ø54，起角 45°。"),
            (
                "W09   4 x D3.4 thru on same PCD   /   t3   bore D17.5",
                "W09 厚 3，中孔 Ø17.5，4 × Ø3.4 通孔，孔系同 W04。",
            ),
            (
                "W09   relief D28.4 x 0.030 +/-0.005 facing W06",
                "W09 轴承侧设 Ø28.4 × 0.030±0.005 避空，按实测选垫。",
            ),
            (
                "W06   12 x 28 x 8   /   fixed outboard, floating inboard",
                "W06 为 12 × 28 × 8，靠轮端定位，靠电机端外圈游动。",
            ),
            (
                "W11   D140 x 38 on D88 seat   /   runout 0.15 max",
                "W11 胎面 Ø140 × 38，轮辋座 Ø88，轮辋安装径跳≤0.15。",
            ),
        ],
    )


def cut(s):
    return s.intersect(box(200, 200, 240, x=-100, z=100))


def shaft(d):
    d.label(23, 355, "A", "W05   /   SHAFT", "车轮法兰轴")
    d.view([cut(spindle())], AXIAL, 231, 291)
    d.line((70, 291), (150, 291), "AXIS")
    d.dim((88, 303), (137, 297), 336)
    d.dim((88, 279), (88, 303), 52, "z")
    d.dim((97, 268), (97, 314), 68, "z")
    d.dim((101, 283), (137, 285), 251)
    d.view([spindle()], TOP, 222, 291)
    d.cross((222, 291), 29)
    d.circle((222, 291), 18, "AXIS")
    d.leader((116, 297), (135, 316), 47, "D12 k5", "Ø12 k5")
    d.label(23, 221, "B", "W04   /   HOUSING", "轴承座剖面与顶视，21 为轴承跨距")
    d.view([cut(carrier())], AXIAL, 206, 135)
    d.line((51, 135), (139, 135), "AXIS")
    d.dim((76, 176), (107, 176), 196)
    d.dim((76, 121), (76, 149), 37, "z")
    d.dim((107, 135), (107, 176), 138, "z")
    for x in (80, 101):
        d.line((x, 117), (x, 153), "AXIS")
    d.dim((80, 121), (101, 121), 82)
    d.view([carrier()], ((0, 1, 0), (1, 0, 0)), 218, 254)
    d.dim((200, 132), (236, 132), 95)
    d.dim((188, 124), (248, 124), 70)
    d.dim((248, 124), (248, 155), 271, "z")
    d.text(
        24,
        55,
        "W04 / W05   42CrMo4 QT    Rp0.2 >= 650 MPa",
        3.9,
        "KEY",
        zh="W04、W05   42CrMo4 调质    屈服强度目标 ≥ 650 MPa",
    )
    d.notes(
        300,
        355,
        571,
        "01   /   W05   SHAFT PROFILE",
        "轴段与配合",
        [
            (
                "Datum A = common axis of D12 k5   /   Ra 0.4   R0.2 max",
                "基准 A 为两轴承位公共轴线。Ø12 k5，Ra 0.4，根部 R≤0.2。",
            ),
            (
                "From motor end   D12 x 36   D16 x 4   D46 x 6   D24 x 3",
                "从电机端起依次为 Ø12 × 36、Ø16 × 4、Ø46 × 6、Ø24 × 3。",
            ),
            (
                "D12 limits 12.001 / 12.009   shoulder face runout 0.010",
                "轴承位 12.001 至 12.009，轴肩对 A 端跳 0.010。",
            ),
            (
                "D socket 6.14 +/-0.02   flat 2.48 +/-0.02   depth 13",
                "D 孔 Ø6.14±0.02，平面距轴线 2.48±0.02，深 13±0.05。",
            ),
            (
                "Groove D11.45-11.50 x 1.10-1.15   near edge 5.85 REF",
                "挡圈槽 Ø11.45 至 11.50，宽 1.10 至 1.15，近端距端面 5.85 参考。",
            ),
            (
                "Near groove wall to shoulder 30.15 +/-0.02   /   W08 t1",
                "槽近端壁至定位轴肩 30.15±0.02，W08 挡圈名义厚 1。",
            ),
            (
                "6 x M4-6H thru PCD36 at 0 deg   /   W10 6 x D4.5",
                "法兰 6 × M4-6H 通孔，分度圆 Ø36，起角 0°。W10 配 Ø4.5。",
            ),
            (
                "D24 h6   radial runout 0.008   /   W10 bore 24.020-24.040",
                "Ø24 h6 对 A 径跳 0.008，W10 轮辋孔 24.020 至 24.040。",
            ),
        ],
        16,
    )
    d.notes(
        300,
        191,
        571,
        "02   /   W04   BEARING STACK",
        "支承尺寸链",
        [
            (
                "D28 H7 limits 28.000 / 28.021   central relief D22",
                "两孔 Ø28 H7，极限 28.000 至 28.021，中间让空 Ø22。",
            ),
            (
                "Inboard depth 10.30 +/-0.02   outboard depth 8 +0.01/0",
                "游动端深 10.30±0.02，定位端深 8.000 至 8.010。",
            ),
            (
                "Bores Ra 0.8   total runout 0.010 to outboard bore axis",
                "座孔 Ra 0.8，游动端相对定位端轴线径向全跳动 0.010。",
            ),
            (
                "W07   D16 / D12.08   grind L = span - clip - B1 - B2 - 0.15",
                "W07 外径 16、内径 12.08。长度取槽肩距减圈厚、两内圈宽和 0.15。",
            ),
            (
                "Axial play to clip 0.10-0.20   /   inboard float >= 0.20",
                "内圈组至挡圈余隙 0.10 至 0.20，游动端外圈距肩≥0.20。",
            ),
            (
                "Shim W09 to 0.02-0.05 outer clearance. Check residual play.",
                "W09 选垫至外圈端隙 0.02 至 0.05，装配后复查径向剩余游隙。",
            ),
        ],
    )


def linkage(d):
    _, upper, fore, _, _ = links()
    d.label(23, 356, "A", "L02   /   UPPER ARM", "大臂正视")
    d.view([upper], FRONT, 112, 279)
    d.line((46, 279), (521, 279), "AXIS")
    for x, r, pcd in ((112, 35, 52), (452, 51, 80)):
        d.line((x, 279 - r - 8), (x, 279 + r + 8), "AXIS")
        d.circle((x, 279), pcd / 2, "AXIS")
    d.dim((112, 314), (452, 330), 349)
    d.dim((77, 244), (77, 314), 49, "z")
    d.dim((503, 228), (503, 330), 540, "z")
    d.dim((278, 255), (278, 303), 278, "z")
    d.leader((112, 253), (152, 228), 107, "J2 OUT   12 x D4.5", "J2 输出端 12 × Ø4.5")
    d.leader((452, 239), (399, 217), -113, "J3 FIX   12 x D3.4", "J3 固定端 12 × Ø3.4")
    d.line((20, 203), (574, 203))
    d.label(23, 184, "B", "L03   /   FOREARM", "前臂正视")
    d.view([fore], FRONT, 76, 121)
    d.line((26, 121), (305, 121), "AXIS")
    d.line((76, 80), (76, 162), "AXIS")
    d.circle((76, 121), 26, "AXIS")
    d.line((296, 86), (296, 155), "AXIS")
    d.dim((76, 86), (296, 86), 64)
    d.dim((76, 86), (76, 156), 23, "z")
    d.notes(
        319,
        184,
        571,
        "03   /   L01-L05",
        "机械臂结构尺寸",
        [
            (
                "7075-T651   /   L02 web t8 +/-0.05   end pad t12",
                "7075-T651，大臂腹板厚 8±0.05，输出垫台厚 12。",
            ),
            (
                "L02   340 +/-0.05   /   axes parallel 0.03 per 100",
                "L02 轴距 340±0.05，轴线平行度 0.03 / 100。",
            ),
            (
                "J2 / J3   PCD52 thru   /   bore D22   /   boss D59",
                "J2、J3 输出端分度圆 Ø52，中孔 Ø22，凸台 Ø59。",
            ),
            (
                "J3 fix   D60 thru   seat D88.020-88.040 x 3 +/-0.02",
                "J3 座通孔 Ø60，止口 Ø88.020 至 88.040，深 3±0.02。",
            ),
            (
                "L03 to J4 face 220 +/-0.05   /   L04 to wrist 100 +/-0.05",
                "肘至 J4 输出面 220±0.05，L04 至腕心 100±0.05。",
            ),
            (
                "J4 fix 13.5 behind output   /   seat limits HM-B05",
                "J4 安装面在输出面后 13.5，止口极限见 HM-B05。",
            ),
            (
                "J1 to J2 92 +/-0.05   /   wrist to J6 face 38 +/-0.05",
                "J1 输出面至肩心 92±0.05，腕心至 J6 输出面 38±0.05。",
            ),
        ],
        16,
    )


def flanges(d):
    for x, j in zip((83, 230, 373, 507), ("J1", "J2", "J4", "J6"), strict=True):
        m = AXES[j]
        label = {"J2": "J2 + J3", "J4": "J4 + J5"}.get(j, j)
        d.text(x, 356, label + "    /    " + m.series.split("-100")[0], 4.7, "HEADING", "center")
        d.view(list(cartridge(m)), TOP, x, 286)
        d.cross((x, 286), 56)
        for radius in (m.fix_pcd / 2, m.out_pcd / 2):
            d.circle((x, 286), radius, "AXIS")
        d.dim((x - m.face / 2, 286), (x + m.face / 2, 286), 220)
        d.text(x, 195, f"i = 100    /    {m.mass:g} kg", 4, "KEY", "center")
    d.notes(
        23,
        169,
        287,
        "01   /   STATOR",
        "固定端 S",
        [
            (
                "J1   D74.020-74.040   4 x M5 thru   PCD88   45 deg",
                "J1 座 Ø74.020 至 74.040，4 × M5 通，分度圆 Ø88，起角 45°。",
            ),
            (
                "J2/J3   D88.020-88.040   12 x D3.4   PCD80   0 deg",
                "J2/J3 座 Ø88.020 至 88.040，12 × Ø3.4，分度圆 Ø80，0°。",
            ),
            (
                "J4/J5   D59.020-59.040   4 x M4 thru   PCD70   45 deg",
                "J4/J5 座 Ø59.020 至 59.040，4 × M4 通，分度圆 Ø70，45°。",
            ),
            (
                "J6   D49.020-49.040   4 x M3 thru   PCD58   45 deg",
                "J6 座 Ø49.020 至 49.040，4 × M3 通，分度圆 Ø58，45°。",
            ),
            (
                "BHA holes tapped on drive. FHA holes tapped on mount.",
                "BHA 由驱动端攻丝，FHA 由安装环攻丝，尺寸待厂家确图。",
            ),
            ("Datum face flat 0.02   /   hole position D0.05", "安装端面平面度 0.02，孔系位置度 Ø0.05。"),
        ],
        16,
    )
    d.notes(
        305,
        169,
        570,
        "02   /   OUTPUT",
        "输出端 O",
        [
            (
                "J1   6 x D5.5   PCD44   M5 depth 7   30 deg",
                "J1 连接盘 6 × Ø5.5，分度圆 Ø44，驱动 M5 深 7，起角 30°。",
            ),
            (
                "J2/J3   12 x D4.5   PCD52   M4 depth 8   0 deg",
                "J2/J3 盘 12 × Ø4.5，分度圆 Ø52，驱动 M4 深 8，0°。",
            ),
            (
                "J4/J5   6 x D4.5   PCD33   M4 depth 5   30 deg",
                "J4/J5 盘 6 × Ø4.5，分度圆 Ø33，驱动 M4 深 5，30°。",
            ),
            (
                "J6   6 x D3.4   PCD25.5   M3 depth 5   30 deg",
                "J6 盘 6 × Ø3.4，分度圆 Ø25.5，驱动 M3 深 5，30°。",
            ),
            (
                "Use CCW from local +X, equal pitch.",
                "面向输出面，以局部 +X 为 0°，逆时针等分，装配按零位找正。",
            ),
            (
                "Radial runout 0.04   /   face runout 0.03 after tightening",
                "工装找正后对角紧固，复测径跳≤0.04、端跳≤0.03。",
            ),
        ],
        16,
    )


def gripper(d):
    obj = hand(84)
    d.label(24, 355, "A", "G01-G12   /   FRONT", "夹爪正视")
    d.view([p.placed for p in obj], FRONT, 143, 360)
    d.line((143, 166), (143, 333), "AXIS")
    d.dim((56, 316), (230, 316), 338)
    d.dim((56, 322), (89, 176), 31, "z")
    d.dim((101, 177), (185, 177), 159)
    d.leader((186, 208), (219, 233), 52, "G12  t2", "G12 厚 2")
    d.label(24, 132, "B", "G02   /   UNDERSIDE", "掌座底视")
    seat = next(p for p in obj if p.code == "G02")
    d.view([seat.placed], UNDER, 143, 90)
    d.line((47, 90), (239, 90), "AXIS")
    d.dim((230, 60), (230, 120), 255, "z")
    for y in (66.5, 113.5):
        d.line((49, y), (236, y), "AXIS")
    d.dim((56, 66.5), (56, 113.5), 33, "z")
    d.notes(
        293,
        354,
        571,
        "01   /   G01-G05",
        "腕部安装与动力",
        [
            (
                "G01   D66 x 6   4 x M3 thru PCD56   45 deg   /   see HM-B05",
                "G01 为 Ø66 × 6，4 × M3 通孔，分度圆 Ø56，45°。腕端见 HM-B05。",
            ),
            (
                "G02   174 x 60 x 6   R3   4 x D3.4   6 x D6 relief depth 3.3",
                "G02 板 174 × 60 × 6，R3，4 × Ø3.4，背面 6 × Ø6 避空深 3.3。",
            ),
            (
                "2 x Pololu #5218   12 V   /   2 x M1.6 x 2.5 per motor",
                "2 × Pololu #5218，12 V，每台 2 × M1.6 × 2.5，旋入 1。",
            ),
            (
                "Motor wall t1.5   pitch 9   D4.2 centre   2 x D1.8",
                "电机壁厚 1.5，孔距 9，中孔 Ø4.2，两侧 Ø1.8。",
            ),
            (
                "G05   D9 x 13.5   D socket 3.12   journal bore 5.020-5.040",
                "G05 套 Ø9 × 13.5，D 孔 Ø3.12，粘接孔 Ø5.020 至 5.040。",
            ),
            (
                "Screw axes Y +/-10.50 +/-0.02   /   Z -61 from wrist",
                "丝杠轴线 Y = ±10.50，公差 ±0.02，距腕心向下 61。",
            ),
        ],
        16,
    )
    d.notes(
        293,
        221,
        571,
        "02   /   G06-G12",
        "导向与夹持",
        [
            (
                "G06   Tr6 x 1 RH 7e   length 64   mate G10 7H   /   2 off",
                "两根 G06 均为 Tr6 × 1 右旋 7e，有效长 64，与 G10 的 7H 配合。",
            ),
            (
                "G06 journal 5.000-5.003 x 14   shoulder D7 x 2",
                "G06 轴颈 Ø5.000 至 5.003，长 14，轴肩 Ø7 × 2。",
            ),
            (
                "G07   2 x MR125 per lead   D12 H7 seats   G08 width 1",
                "每根 2 × MR125，座孔 Ø12 H7，G08 厚 1，按实测选配。",
            ),
            (
                "G09   2 x D6 h6 x 174   pitch 47 +/-0.01   parallel 0.015/160",
                "G09 双杆 Ø6 h6 × 174，中心距 47±0.01，平行度 0.015 / 160。",
            ),
            (
                "G10   POM   2 x D6.030-6.050 thru   backlash 0.04-0.12",
                "G10 为 POM，2 × Ø6.030 至 6.050，螺纹轴向回差 0.04 至 0.12。",
            ),
            (
                "G11   4 x D3.4 per finger   6.5 x 15.5   /   M3 x 12",
                "每指 4 × Ø3.4，孔距 6.5 × 15.5，M3 × 12 连接至滑座。",
            ),
            (
                "G12   30 x 48   t2 +/-0.1 with adhesive   parallel 0.15/48",
                "G12 垫 30 × 48，含胶厚 2±0.1，两指面平行度 0.15 / 48。",
            ),
            (
                "Clear opening 52-132   /   pad centre 159 below wrist",
                "净开口 52 至 132，胶垫中心在腕心下方 159，工具中心偏置 152。",
            ),
            (
                "End access D13   /   verify both limits before fitting rods",
                "端部 Ø13 为装配孔，装导杆前核对两侧限位与丝杠行程。",
            ),
        ],
        16,
    )


SHEETS = [
    (deck, "Deck", "Deck & supports", "承力底板与支承", "B01-B05"),
    (wheel_layout, "Wheel", "Wheel drive", "轮驱装配与接口", "W01-W11"),
    (shaft, "Shaft", "Spindle & housing", "法兰轴与轴承座", "W04-W10"),
    (linkage, "Links", "Arm links", "机械臂连杆", "L01-L05"),
    (flanges, "Flanges", "Servo flanges", "伺服与减速器安装面", "J1-J6"),
    (gripper, "Hand", "Gripper drive", "夹爪传动与导向", "G01-G12"),
]


def drawings(out, font=None, dwg=False):
    pdf = Canvas(str(out / "HM-B-Drawings.pdf"))
    pdf.setTitle("HomeMate Rev B | 机械接口图册")
    font_name = register_fonts(font)
    for k, (fn, stem, en, zh, codes) in enumerate(SHEETS, 1):
        d = Drawing(pdf, font_name, k, 2 if k == 1 else 1, en, zh, codes)
        fn(d)
        path = out / f"HM-B{k:02}-{stem}.dxf"
        d.finish(path)
        if dwg:
            convert(path)
    pdf.save()

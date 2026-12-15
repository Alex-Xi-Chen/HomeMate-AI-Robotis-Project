"""HomeMate HM-01 through HM-03. Dimensions are model-space millimetres."""

from collections import Counter
from pathlib import Path

from reportlab.pdfgen.canvas import Canvas

from .assembly import HOME, LIFT, frames
from .projection import FRONT, ISO, RIGHT, TOP, project
from .sheet import Sheet, register_fonts


def general(sheet, view):
    d = sheet
    z0, x, y = 196, 278, 868
    d.label(52, 1045, "A", "FRONT  /  XZ", "正视图")
    d.label(672, 1045, "B", "RIGHT  /  YZ", "右视图")
    d.label(1134, 1045, "C", "TOP  /  XY", "俯视图")
    for abscissa in (649, 1110):
        d.line((abscissa, 112), (abscissa, 1078))
    d.geometry(view("home", FRONT), (x, z0))
    d.geometry(view("home", RIGHT), (y, z0))
    d.line((x - 165, z0), (x + 180, z0))
    d.line((y - 195, z0), (y + 195, z0))

    f = frames(HOME)

    def point(name):
        u, _, w = f[name].toTuple()[0]
        return (x + u, z0 + w)

    shoulder, elbow, wrist, tcp = map(point, ("shoulder", "elbow", "wrist", "tcp"))
    for p in (shoulder, elbow, wrist):
        d.cross(p, 48)
    d.cross((x, z0 + 70), 82)
    d.line(shoulder, elbow, "AXIS")
    d.line(elbow, wrist, "AXIS")
    d.line(wrist, tcp, "AXIS")
    d.circle(tcp, 6)
    d.cross(tcp, 13)
    d.text(tcp[0] + 11, tcp[1] + 10, "TCP", 3.5, "KEY")
    d.dim(shoulder, elbow, 64, "aligned")
    d.dim(elbow, wrist, 84, "aligned")
    d.dim((x, z0), (wrist[0], wrist[1] + 32), 69, "z")
    d.dim((x, z0), shoulder, 106, "z")
    d.dim((x + 70, z0), tcp, 611, "z")
    d.dim((x, shoulder[1] + 39), tcp, z0 + 508)
    d.dim((x - 70, z0 + 70), (x + 70, z0 + 70), 149)
    d.leader((x + 24, shoulder[1] - 8), (x + 110, shoulder[1] - 58), 66, "J1 / J2")
    d.leader((x + 96, z0 + 434), (x + 189, z0 + 390), 69, "C03   RGB")
    d.leader((elbow[0] + 19, elbow[1] - 11), (x + 18, z0 + 628), 52, "J3")
    d.leader((x + 13, z0 + 238), (x + 194, z0 + 206), 65, "B09")

    d.line((y, z0 - 15), (y, wrist[1] + 52), "AXIS")
    d.line((y - 198, z0 + 70), (y + 195, z0 + 70), "AXIS")
    for s in (1, -1):
        d.line((y + s * 154, z0 - 16), (y + s * 154, z0 + 158), "AXIS")
    d.dim((y - 154, z0), (y + 154, z0), 165)
    d.dim((y - 174, z0 + 70), (y + 174, z0 + 70), 129)
    d.dim((y - 143, z0 + 90), (y + 143, z0 + 90), z0 + 226)
    d.dim((y + 174, z0), (y + 96, z0 + 434), 1075, "z")
    d.dim((y, z0 + 434), (y + 96, z0 + 434), z0 + 500)
    d.leader((y - 23, wrist[1] + 6), (y - 100, wrist[1] + 42), -66, "J4 / J5 / J6")
    d.leader((y - 19, z0 + 610), (y - 92, z0 + 578), -74, "G02   x2")
    d.leader((y - 26, z0 + 323), (y - 106, z0 + 363), -60, "B10")

    x, y = 1319, 790
    d.geometry(view("home", TOP), (x, y))
    d.line((x - 186, y), (x + 310, y), "AXIS")
    d.line((x, y - 196), (x, y + 190), "AXIS")
    d.cross((x + 204, y), 46)
    d.dim((x + elbow[0] - 278 - 39, y + 37), (x + 288, y + 16), 997)
    for abscissa in (x - 115, x + 115):
        d.cross((abscissa, y), 8)
    d.dim((x - 115, y), (x + 115, y), 590)
    d.text(x - 74, 566, "Support ball centres", 3.5, zh="前后辅助球中心距")
    d.leader((x + 92, y + 96), (x + 157, y + 135), 91, "C03   RGB")
    d.text(x + 296, y + 10, "+X", 3.4, "KEY")
    d.text(x + 9, y + 175, "+Y", 3.4, "KEY")

    d.line((1131, 540), (1639, 540))
    d.label(1134, 502, "D", "HOME POSITION", "收纳姿态")
    data = [
        ("Overall  /  L x W x H", "整机长 × 宽 × 高", "440.8 x 348 x 784"),
        ("Wheel diameter / track", "驱动轮直径 / 轮距", "140 / 308"),
        ("Joint spacing  /  J2-J3, J3-J4", "大臂 / 前臂轴距", "340 / 320"),
        ("Jaw clearance  /  HOME", "夹爪净开口", "126"),
        ("Tool centre  /  X, Y, Z", "工具中心坐标  X, Y, Z", "204, 0, 600"),
        ("Wrist to TCP", "腕心至工具中心", "152"),
    ]
    for i, (en, zh, val) in enumerate(data):
        row = 453 - 43 * i
        d.line((1134, row - 14), (1636, row - 14))
        d.text(1140, row, en, 4.3, zh=zh)
        d.text(1630, row, val, 4.3, "HEADING", "right")
    d.text(
        1139,
        180,
        "Origin at floor below axle midpoint. +X forward, +Y left, +Z up.",
        3.5,
        zh="原点位于轮轴中点的地面投影，+X 向前，+Y 向左，+Z 向上。",
    )
    d.text(
        1139,
        146,
        "Named views. Width includes hub covers. See HM-02 for jaw detail.",
        3.5,
        zh="各视图独立标注方向。宽度含轮毂盖，夹爪详图见 HM-02。",
    )


def gripper(d, view):
    for x in (245, 373):
        d.line((x, 54), (x, 370))
    d.label(19, 360, "A", "OPEN  /  FRONT", "张开正视")
    d.label(253, 360, "B", "RIGHT", "右视")
    d.label(384, 360, "C", "GRIP  /  FRONT", "持杯正视")
    z = 302
    for x, model, direction in (
        (133, "homehand", FRONT),
        (306, "homehand", RIGHT),
        (476, "lifthand", FRONT),
    ):
        d.geometry(view(model, direction), (x, z))
        d.cross((x, z), 36)
        d.line((x, z - 212), (x, z - 34), "AXIS")
        d.cross((x, z - 152), 9, "KEY")
        d.circle((x, z - 152), 2.5, "KEY")
    x = 133
    d.dim((x - 82, z - 37), (x + 82, z - 20), 344)
    d.dim((x - 63, z - 182), (x + 63, z - 182), 99)
    d.dim((x - 84, z - 148), (x + 84, z - 148), 77)
    d.dim((x - 72, z - 184), (x, z), 25, "z")
    d.dim((x, z - 152), (x, z), 231, "z")
    d.text(x + 6, z - 147, "TCP", 3.2, "KEY")
    d.leader((x + 22, z + 10), (x + 40, z + 20), 27, "A06")
    d.leader((x + 30, z - 37), (x + 47, z + 2), 22, "G01")
    d.leader((x - 71, z - 113), (x - 41, z - 88), 23, "G02")
    d.text(x, 56, "Nominal range  52 - 132 mm", 3.4, align="center", zh="夹爪净开口范围   52 至 132 mm")
    x = 306
    d.dim((x - 27, z - 20), (x + 27, z - 20), 344)
    d.dim((x - 22, z - 182), (x + 22, z - 182), 99)
    d.dim((x - 20, z - 184), (x - 20, z - 54), 259, "z")
    d.dim((x + 27, z - 54), (x + 27, z - 20), 356, "z")
    d.leader((x + 16, z - 84), (x + 31, z - 104), 20, "G03")
    d.text(x, 56, "Slide travel per jaw   40 mm", 3.4, align="center", zh="单指行程   40 mm")
    x = 476
    d.dim((x - 42, z - 207), (x + 42, z - 207), 75)
    d.dim((x + 42, z - 207), (x + 42, z - 97), 566, "z")
    d.text(x + 6, z - 147, "TCP", 3.2, "KEY")
    d.leader((x + 21, z - 187), (x + 49, z - 205), 22, "R01")
    d.leader((x - 22, z + 7), (x - 47, z + 16), -26, "A06")
    d.text(
        x, 56, "Reference cup   OD 84 x H 110 mm", 3.4, align="center", zh="参考杯   外径 84 mm，高 110 mm"
    )


def schedule(d, view, lift):
    d.line((1044, 112), (1044, 1080))
    d.label(52, 1045, "A", "LIFT  /  AXONOMETRIC", "持杯姿态轴测图")
    d.label(1074, 1045, "B", "PARTS  /  LIFT", "持杯装配明细")
    x, y = 341, 302
    d.geometry(view("lift", ISO), (x, y))
    for u, v, a, b, width, code, zh in [
        (-84, 3, -155, -28, -98, "W03   Cap", "W03   轮毂盖"),
        (-123, 138, -188, 173, -79, "B04   Cover", "B04   传感器罩"),
        (-18, 236, -146, 263, -115, "B09   Column", "B09   回转立柱"),
        (-40, 375, -153, 405, -106, "A02   Drum", "A02   关节筒"),
        (86, 466, -77, 541, -175, "A04   Upper arm", "A04   大臂"),
        (161, 573, 76, 668, -136, "A03   Joint cap", "A03   关节端盖"),
        (321, 584, 355, 675, 121, "A05   Forearm", "A05   前臂"),
        (470, 588, 550, 632, 103, "A06   Wrist", "A06   腕部外罩"),
        (509, 539, 569, 573, 84, "G01   Palm", "G01   掌座"),
        (516, 473, 582, 481, 72, "G02   Jaw", "G02   夹指"),
        (463, 418, 541, 350, 112, "R01   Cup", "R01   参考杯"),
        (133, 412, 209, 335, 126, "C03   Camera", "C03   相机"),
    ]:
        d.leader((x + u, y + v), (x + a, y + b), width, code, zh)
    d.line((53, 205), (1010, 205))
    d.text(58, 165, "TCP   X 510   /   Y 44   /   Z 575 mm", 4.5, "KEY")
    d.text(
        58,
        131,
        "Wrist axes J4, J5 and J6 share one centre. Cup and fill are for reference.",
        3.7,
        zh="腕部三轴 J4、J5、J6 共用一个旋转中心，以外罩表示。杯子和液面仅用于演示抓取姿态。",
    )
    counts = Counter(p.code for p in lift)
    parts = {p.code: p for p in lift}
    for x, title, zh in [
        (1084, "PART ID", "零件号"),
        (1285, "DESCRIPTION", "名称"),
        (1485, "GROUP", "组件"),
        (1587, "QTY", "数量"),
    ]:
        d.text(x, 1002, title, 3.6, "KEY", zh=zh)
    groups = {
        "A": ("ARM", "机械臂"),
        "B": ("BASE", "底盘"),
        "C": ("VISION", "视觉"),
        "G": ("GRIP", "夹爪"),
        "R": ("REF", "参考物"),
        "W": ("DRIVE", "车轮"),
    }
    d.line((1074, 989), (1636, 989), "KEY")
    for i, (code, item) in enumerate(sorted(parts.items())):
        y = 972 - 25 * i
        group, zh = groups[code[0]]
        d.text(1084, y, code, 3.8, "HEADING")
        d.text(1285, y, code.split("_")[-1], 3.8, zh=item.label)
        d.text(1485, y, group, 3.6, zh=zh)
        d.text(1600, y, str(counts[code]), 3.8, "HEADING", "center")
        d.line((1074, y - 8), (1636, y - 8))
    d.text(
        1084,
        122,
        "45 ROBOT SOLIDS   +   2 REFERENCE SOLIDS",
        4,
        "KEY",
        zh="机器人   45 件      /      参考物   2 件",
    )


def export_drawings(out: Path, home, lift, font=None):
    font_name = register_fonts(font)
    pdf = Canvas(str(out / "HomeMate.pdf"))
    pdf.setTitle("HomeMate | Mobile manipulator | HM-01 to HM-03")
    pdf.setAuthor("HomeMate")

    def view(key, plane):
        is_home = key.startswith("home")
        parts = home if is_home else lift
        if key.endswith("hand"):
            inv = frames(HOME if is_home else LIFT)["wrist"].inverse
            solids = [p.placed.moved(inv) for p in parts if p.code.startswith(("G", "A06", "A07", "R"))]
        else:
            solids = [p.placed for p in parts]
        return project(solids, plane)

    s = Sheet(pdf, font_name, 1, 2, "GENERAL ARRANGEMENT", "六轴移动机器人总装图", "HM01-Home")
    general(s, view)
    s.finish(out / "HM01-Home.dxf")
    s = Sheet(pdf, font_name, 2, 1, "PARALLEL GRIPPER", "平行夹爪详图", "HM01 / HM02")
    gripper(s, view)
    s.finish(out / "HM02-Gripper.dxf")
    s = Sheet(pdf, font_name, 3, 2, "ASSEMBLY INDEX", "持杯装配与零件索引", "HM02-Lift")
    schedule(s, view, lift)
    s.finish(out / "HM03-Index.dxf")
    pdf.save()

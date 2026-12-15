"""Drive schedules, fastener calculations and an editable first-article record."""

from math import pi

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .arm import AXES
from .export import csv_write
from .loads import CASE, SPEED, gear_screen
from .spec import FITS, purchase

FASTENERS = {
    "J1S": "B04 回转支筒",
    "J1O": "L01 肩座",
    "J2S": "L01 肩座",
    "J2O": "L02 大臂",
    "J3S": "L02 大臂",
    "J3O": "L03 前臂",
    "J4S": "L03 前臂",
    "J4O": "L04 滚转桥",
    "J5S": "L04 滚转桥",
    "J5O": "L05 俯仰桥",
    "J6S": "L05 俯仰桥",
    "J6O": "G01 换接盘",
    "WM": "轮电机端盖",
    "WC": "轴承压盖",
    "WR": "车轮法兰",
    "WBm": "底板至电机板",
    "WBc": "底板至轴承座",
    "BF": "万向球支腿",
    "BT": "支筒底法兰",
    "BC": "相机立杆",
    "GM": "夹爪电机",
    "GP": "掌座",
    "GJ": "指座至螺母",
}


def joint_summary(axes):
    for axis, m in AXES.items():
        data = [r for r in axes if r["axis"] == axis]
        high = max(data, key=lambda r: r["Tneed"])
        yield [
            axis,
            m.series,
            high["case"],
            high["Tneed"],
            m.stall,
            m.peak,
            max(r["Fr"] for r in data),
            max(r["Fa"] for r in data),
            max(r["M"] for r in data),
            min(r["fs"] for r in data),
            max(r["combined"] for r in data),
        ]


def tables(home, results):
    axes, tips, screws, w, g = results
    yield (
        "选型与自制",
        ["类别", "型号或名称", "总数", "对应模型编号", "规格或选项，需复核供方图"],
        list(purchase(home)),
        [15, 34, 9, 36, 57],
    )
    yield (
        "关节选型",
        [
            "轴",
            "候选系列与选项",
            "最重工况",
            "需求 Nm",
            "零速 Nm",
            "峰值 Nm",
            "Fr N",
            "Fa N",
            "倾覆 Nm",
            "最小静系数",
            "组合比",
        ],
        list(joint_summary(axes)),
        [8, 34, 14] + 8 * [14],
    )
    rows = []
    for key, m in AXES.items():
        rows.append(
            [
                key,
                100,
                60,
                SPEED * 30 / pi,
                m.current,
                m.peak_current,
                m.mass,
                m.dia,
                m.out_pcd,
                m.fix_pcd,
                m.dynamic,
                m.static,
                m.radial,
                m.axial,
                m.permissible,
            ]
        )
    yield (
        "驱动与支承",
        [
            "轴",
            "速比",
            "最高 rpm",
            "设计 rpm",
            "零速 A",
            "峰值 A",
            "质量 kg",
            "止口 mm",
            "输出 PCD",
            "固定 PCD",
            "C N",
            "C0 N",
            "Fr 限 N",
            "Fa 限 N",
            "M 限 Nm",
        ],
        rows,
        [8] + 14 * [12],
    )
    yield (
        "减速器寿命筛选",
        ["轴", "类型", "速比", "TN Nm", "Ln h", "输入 rpm", "万小时等效上限 Nm", "最大算例 Nm"],
        [
            [
                axis,
                "CSG-2A" if m.bha else "HFUC-2A",
                100,
                *gear_screen(m),
                max(a["Tneed"] for a in axes if a["axis"] == axis),
            ]
            for axis, m in AXES.items()
        ],
        [10, 18, 10, 14, 14, 16, 26, 18],
    )
    yield (
        "姿态与重心",
        ["工况", "总重 kg", "X mm", "Y mm", "Z mm", "支承边距 mm", *[f"J{k} rad" for k in range(1, 7)]],
        [list(t.values()) + list(CASE[t["case"]]) for t in tips],
        [13] * 12,
    )
    yield (
        "逐轴校核",
        [
            "工况",
            "轴",
            "负载 kg",
            "重力 Nm",
            "J负载 kgm²",
            "J折算 kgm²",
            "需求 Nm",
            "零速 Nm",
            "峰值 Nm",
            "利用率",
            "Fr N",
            "Fa N",
            "倾覆 Nm",
            "Pc N",
            "P0 N",
            "静系数",
            "组合比",
        ],
        [list(r.values()) for r in axes],
        [13, 8] + [13] * 15,
    )
    rows = [
        [
            r["group"],
            FASTENERS[r["group"]],
            r["code"],
            r["n"],
            r["grade"],
            r["torque"],
            r["f0"],
            r["fmin"],
            r["fmax"],
            r["extra"],
            r["proof_use"],
            r["slip"] or None,
            r["slip_use"] or None,
            r["note"],
        ]
        for r in screws
    ]
    yield (
        "紧固件",
        [
            "组",
            "连接处",
            "编号",
            "数量",
            "等级",
            "试验 Nm",
            "预紧 N",
            "最小 N",
            "最大 N",
            "附加载荷估算 N",
            "保证载荷比",
            "抗滑 Nm",
            "抗滑利用率",
            "名义螺纹，深度 mm",
        ],
        rows,
        [10, 22, 22, 9, 10, 11, 12, 12, 12, 15, 12, 12, 13, 61],
    )
    yield (
        "首件检验",
        [
            "编号",
            "被检特征",
            "下限 mm",
            "上限 mm",
            "形位、表面与装配附加要求",
            "建议检具",
            "实测 mm",
            "尺寸判定",
            "其他项目记录 / 签名",
        ],
        FITS,
        [13, 32, 13, 13, 58, 30, 13, 15, 32],
    )
    yield (
        "轮驱与夹爪",
        ["组别", "校核项", "估算值", "单位"],
        [
            *[
                ["轮驱", k, w[v], unit]
                for k, v, unit in [
                    ("设计总质量", "kg", "kg"),
                    ("转速需求", "rpm_need", "rpm"),
                    ("单轮需求", "T", "Nm"),
                    ("电流", "I", "A"),
                    ("负载转速", "rpm", "rpm"),
                    ("内端反力幅值", "Fr_in", "N"),
                    ("外端反力", "Fr_out", "N"),
                    ("外端静系数", "fs", "倍"),
                    ("理论 L10h", "life", "h"),
                    ("轴肩等效应力", "stress", "MPa"),
                ]
            ],
            *[
                ["夹爪", k, g[v], unit]
                for k, v, unit in [
                    ("单侧法向力", "N", "N"),
                    ("干态防滑系数", "safety", "倍"),
                    ("单根推力", "Fa", "N"),
                    ("单机扭矩", "T", "Nm"),
                    ("电流", "I", "A"),
                    ("负载转速", "rpm", "rpm"),
                    ("126 到 84", "close_s", "s"),
                    ("全程", "stroke_s", "s"),
                ]
            ],
        ],
        [14, 26, 18, 12],
    )


def schedules(out, home, results):
    wb = Workbook()
    wb.remove(wb.active)
    for name, header, data, widths in tables(home, results):
        csv_write(out / (name + ".csv"), header, data)
        ws = wb.create_sheet(name)
        ws.append(header)
        for raw in data:
            row = [float(v) if isinstance(v, float) else v for v in raw]
            ws.append(row)
            if name == "首件检验":
                i = ws.max_row
                ws[f"H{i}"] = f'=IF(ISNUMBER(G{i}),IF(AND(G{i}>=C{i},G{i}<=D{i}),"合格","超差"),"待测")'
        for n, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(n)].width = width
        ws.freeze_panes = "C2"
        ws.auto_filter.ref = ws.dimensions
        ws.sheet_view.showGridLines = False
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_title_rows = "1:1"
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A3
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        for i, row in enumerate(ws.iter_rows(), 1):
            ws.row_dimensions[i].height = 38 if i == 1 else 34
            for j, c in enumerate(row, 1):
                color = "173449" if i == 1 else ("EDF5F7" if i % 2 == 0 else "F9FBFC")
                if i > 1 and j in (7, 9) and name == "首件检验":
                    color = "FFF0CF"
                c.fill = PatternFill("solid", fgColor=color)
                c.font = Font(
                    name="Microsoft YaHei",
                    color="FFFFFF" if i == 1 else "163548",
                    size=10,
                    bold=(i == 1 or j == 1),
                )
                c.alignment = Alignment(vertical="center", wrap_text=True)
                if isinstance(c.value, float):
                    c.number_format = "0.00000" if name == "轮驱与夹爪" else "0.000"
        if name == "首件检验":
            ws.conditional_formatting.add(
                f"H2:H{ws.max_row}",
                CellIsRule(operator="equal", formula=['"超差"'], fill=PatternFill("solid", fgColor="FFC4AE")),
            )
    target = out / "HM-B-Spec.xlsx"
    wb.save(target)
    check = load_workbook(target)
    assert check["首件检验"].max_row == len(FITS) + 1
    assert sum(c.value for c in check["紧固件"]["D"][1:]) == sum(p.code.startswith("S") for p in home)
    check.close()

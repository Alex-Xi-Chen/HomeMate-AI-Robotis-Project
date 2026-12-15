"""One source of vector linework for editable DXF and printable PDF."""

from math import atan2, cos, degrees, dist, sin

import ezdxf
from ezdxf.enums import TextEntityAlignment
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont

# AutoCAD colour index, paper lineweight in hundredths of a mm, PDF ink
PENS = {
    "PROFILE": (7, 40, "#152D41"),
    "AXIS": (4, 18, "#438BA1"),
    "DIM": (151, 25, "#07579A"),
    "FRAME": (7, 50, "#192F41"),
    "RULE": (8, 18, "#85A1B3"),
    "NOTE": (7, 25, "#304E61"),
    "KEY": (3, 35, "#00786F"),
    "HEADING": (7, 35, "#122F44"),
}


def register_fonts(font):
    if font:
        pdfmetrics.registerFont(TTFont("Chinese", str(font)))
        return "Chinese"
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    return "STSong-Light"


class Sheet:
    def __init__(self, canvas, font, sheet, scale, title, chinese, source):
        self.c = canvas
        self.font = font
        self.s = s = scale
        self.doc = d = ezdxf.new("R2000", units=ezdxf.units.MM)
        self.model = d.modelspace()
        w, h = (1682, 1188) if scale == 2 else (594, 420)
        self.width, self.height = w, h
        canvas.setPageSize((w * mm / s, h * mm / s))
        canvas.scale(mm / s, mm / s)
        canvas.setLineJoin(1)
        canvas.setLineCap(1)
        d.linetypes.add("HM_CENTER", pattern=[15 * s, 9 * s, -2 * s, 2 * s, -2 * s])
        for name, (aci, weight, _) in PENS.items():
            d.layers.add(
                name, color=aci, lineweight=weight, linetype="HM_CENTER" if name == "AXIS" else "Continuous"
            )
        d.styles.add("HM_Text", font="arial.ttf")
        d.dimstyles.new(
            "HM_MM",
            dxfattribs={
                "dimtxt": 3.6 * s,
                "dimasz": 3 * s,
                "dimgap": 1 * s,
                "dimexe": 2 * s,
                "dimexo": 1.3 * s,
                "dimtad": 1,
                "dimdec": 1,
                "dimzin": 8,
                "dimtxsty": "HM_Text",
                "dimdsep": ord("."),
                "dimlfac": 1.0,
            },
        )
        d.header["$DIMSTYLE"] = "HM_MM"
        d.header["$MEASUREMENT"] = 1
        d.header["$LWDISPLAY"] = 1
        d.set_modelspace_vport(height=1.04 * h, center=(w / 2, h / 2))
        self.model.dxf.extmin = (0, 0, 0)
        self.model.dxf.extmax = (w, h, 0)
        self._frame(sheet, title, chinese, source)

    def ink(self, pen):
        _, weight, color = PENS[pen]
        self.c.setStrokeColor(HexColor(color))
        self.c.setFillColor(HexColor(color))
        self.c.setLineWidth(weight * self.s / 100)
        if pen == "AXIS":
            self.c.setDash([i * self.s for i in (9, 2, 2, 2)])
        else:
            self.c.setDash()

    def line(self, a, b, pen="RULE"):
        self.ink(pen)
        self.model.add_line(a, b, dxfattribs={"layer": pen})
        self.c.line(*a, *b)

    def rect(self, a, b, pen="RULE"):
        x, y = a
        u, v = b
        for p, q in ((a, (u, y)), ((u, y), b), (b, (x, v)), ((x, v), a)):
            self.line(p, q, pen)

    def circle(self, a, r, pen="KEY"):
        self.ink(pen)
        self.model.add_circle(a, r, dxfattribs={"layer": pen})
        self.c.circle(*a, r)

    def cross(self, a, r, pen="AXIS"):
        x, y = a
        self.line((x - r, y), (x + r, y), pen)
        self.line((x, y - r), (x, y + r), pen)

    def text(self, x, y, value, size=4, pen="NOTE", align="left", zh=None):
        """Set the text by its baseline. DXF uses portable Latin labels."""
        height = size * self.s
        self.ink(pen)
        attrs = {"style": "HM_Text", "height": height, "layer": pen}
        entity = self.model.add_text(value, dxfattribs=attrs)
        entity.set_placement((x, y), align=TextEntityAlignment[align.upper()])
        face = "Helvetica-Bold" if pen in ("HEADING", "KEY") else "Helvetica"
        if self.font == "Chinese":
            face = self.font
        self.c.setFont(self.font if zh else face, height * (1.19 if zh else 1.36))
        draw = {
            "left": self.c.drawString,
            "center": self.c.drawCentredString,
            "right": self.c.drawRightString,
        }[align]
        draw(x, y, zh or value)

    def _frame(self, number, title, chinese, source):
        w, h, s = self.width, self.height, self.s
        m = 11 * s
        self.rect((m, m), (w - m, h - m), "FRAME")
        self.line((m, h - 41 * s), (w - m, h - 41 * s), "FRAME")
        self.text(20 * s, h - 31 * s, "HomeMate", 9.5, "HEADING")
        self.line((99 * s, h - 33 * s), (99 * s, h - 19 * s), "KEY")
        self.text(108 * s, h - 30 * s, title, 6.1, "KEY", zh=chinese + "   /   " + title)
        self.text(w - 20 * s, h - 30 * s, f"HM-{number:02d}   /   REV A", 5.2, "HEADING", "right")
        y = 45 * s
        self.line((m, y), (w - m, y), "FRAME")
        for x in (w - 230 * s, w - 147 * s, w - 100 * s, w - 55 * s):
            self.line((x, m), (x, y), "RULE")
        self.text(
            19 * s,
            31 * s,
            "DESIGN STUDY   /   STATIC ENVELOPE",
            4.6,
            "HEADING",
            zh="概念设计    /    静态外形与装配参考",
        )
        self.text(
            19 * s,
            19 * s,
            "No manufacturing tolerances. Verify interfaces before fabrication.",
            3.2,
            zh="未定义制造公差、紧固件及传动结构。实物加工前需另行设计与校核。",
        )
        for pos, name, value in (
            (222, "ASSEMBLY", source),
            (139, "SCALE", f"1 : {s}"),
            (92, "SHEET", f"A{3 - s}   /   mm"),
            (47, "PAGE", f"0{number} / 03"),
        ):
            self.text(w - pos * s, 33 * s, name, 3, "NOTE")
            self.text(w - pos * s, 19 * s, value, 4.6, "KEY")

    def label(self, x, y, mark, name, zh):
        s = self.s
        self.text(x, y, mark, 5.1, "KEY")
        self.text(x + 13 * s, y, name, 4.6, "HEADING", zh=zh + "   /   " + name)

    def geometry(self, curves, origin):
        x, y = origin
        attrs = {"layer": "PROFILE"}
        self.ink("PROFILE")
        for kind, p, *args in curves:
            a, b = x + p[0], y + p[1]
            if kind == "line":
                t = (x + args[0][0], y + args[0][1])
                self.model.add_line((a, b), t, dxfattribs=attrs)
                self.c.line(a, b, *t)
            elif kind == "circle":
                self.model.add_circle((a, b), args[0], dxfattribs=attrs)
                self.c.circle(a, b, args[0])
            else:
                r, start, end = args
                self.model.add_arc((a, b), r, start, end, dxfattribs=attrs)
                self.c.arc(a - r, b - r, a + r, b + r, start, (end - start) % 360)

    def dim(self, a, b, pos, orientation="x"):
        """pos is a drawing coordinate for x/y, a signed offset for an aligned dim."""
        s = self.s
        options = {"dimstyle": "HM_MM", "dxfattribs": {"layer": "DIM"}}
        if orientation == "aligned":
            angle = atan2(b[1] - a[1], b[0] - a[0])
            offset = (-pos * sin(angle), pos * cos(angle))
            start, end = [(p[0] + offset[0], p[1] + offset[1]) for p in (a, b)]
            dimension = self.model.add_aligned_dim(a, b, pos, **options)
        else:
            horizontal = orientation == "x"
            start, end = [(p[0], pos) if horizontal else (pos, p[1]) for p in (a, b)]
            dimension = self.model.add_linear_dim(start, a, b, angle=0 if horizontal else 90, **options)
        value = dist(start, end)
        dimension.dimension.dxf.actual_measurement = value
        dimension.render()
        self.ink("DIM")
        self.c.line(*start, *end)
        for p, q in ((a, start), (b, end)):
            length = dist(p, q)
            if length > 1.3 * s:
                dx, dy = ((q[j] - p[j]) * s / length for j in (0, 1))
                self.c.line(p[0] + 1.3 * dx, p[1] + 1.3 * dy, q[0] + 2 * dx, q[1] + 2 * dy)
        angle = degrees(atan2(end[1] - start[1], end[0] - start[0]))
        for i, tip in enumerate((start, end)):
            self.c.saveState()
            self.c.translate(*tip)
            self.c.rotate(angle + 180 * i)
            p = self.c.beginPath()
            p.moveTo(0, 0)
            p.lineTo(3 * s, 0.58 * s)
            p.lineTo(3 * s, -0.58 * s)
            p.close()
            self.c.drawPath(p, stroke=0, fill=1)
            self.c.restoreState()
        self.c.saveState()
        self.c.translate((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
        self.c.rotate(angle if -90 < angle <= 90 else angle - 180)
        self.c.setFont(self.font if self.font == "Chinese" else "Helvetica-Bold", 5.3 * s)
        self.c.drawCentredString(0, 1.55 * s, f"{value:.1f}".removesuffix(".0"))
        self.c.restoreState()

    def leader(self, tip, elbow, length, label, zh=None):
        x, y = elbow
        self.circle(tip, 0.95 * self.s, "KEY")
        self.line(tip, elbow, "KEY")
        self.line(elbow, (x + length, y), "KEY")
        self.text(x + length, y + 2 * self.s, label, 3.8, "KEY", "right" if length > 0 else "left", zh=zh)

    def finish(self, path):
        self.doc.saveas(path)
        doc = ezdxf.readfile(path)
        audit = doc.audit()
        if audit.errors or audit.fixes:
            raise ValueError(f"DXF audit failed: {audit.errors} {audit.fixes}")
        self.c.showPage()

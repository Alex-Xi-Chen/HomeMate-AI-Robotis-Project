"""Optional CAD checks. Install requirements-cad.txt before running these."""

import math
from collections import Counter

import pytest

cq = pytest.importorskip("cadquery")
pytest.importorskip("ezdxf")
pytest.importorskip("reportlab")
from homemate.cad.assembly import HOME, LIFT, frames, robot
from homemate.cad.export import check_interference
from homemate.cad.solidworks import matrix


@pytest.mark.parametrize("angles, tcp", [(HOME, (204, 0, 600)), (LIFT, (510, 44, 575))])
def test_arm_centres_and_tool_frame(angles, tcp):
    chain = frames(angles)

    def origin(name):
        return chain[name].toTuple()[0]

    assert origin("shoulder") == pytest.approx((0, 0, 394))
    assert math.dist(origin("shoulder"), origin("elbow")) == pytest.approx(340)
    assert math.dist(origin("elbow"), origin("wrist")) == pytest.approx(320)
    assert origin("roll") == pytest.approx(origin("wrist"))
    assert origin("tcp") == pytest.approx(tcp)


def test_robot_envelope_and_instances():
    parts = robot()
    assert len(parts) == 45
    assert len({p.code for p in parts}) == 31
    b = cq.Compound.makeCompound([p.placed for p in parts]).BoundingBox()
    assert (b.xlen, b.ylen, b.zlen) == pytest.approx((440.782825, 348, 784))
    assert b.zmin == pytest.approx(0, abs=1e-6)
    jaws = [p.placed for p in parts if p.code == "G02_Jaw"]
    assert jaws[0].distance(jaws[1]) == pytest.approx(126)
    check_interference(parts)


def test_grip_is_contact_and_not_interpenetration():
    lift = robot(LIFT, gap=84, cup=True)
    assert Counter(p.code for p in robot()) == Counter(p.code for p in lift if p.code[0] != "R")
    cup = next(p.placed for p in lift if p.code == "R01_Mug")
    jaws = [p.placed for p in lift if p.code == "G02_Jaw"]
    assert len(jaws) == 2
    for jaw in jaws:
        assert jaw.distance(cup) < 1e-5
    check_interference(lift)
    with pytest.raises(ValueError):
        robot(LIFT, gap=70, cup=True)
    with pytest.raises(ValueError):
        robot(gap=140)


def test_solidworks_matrix_recovers_part_placement():
    for item in robot(LIFT, gap=84, cup=True):
        tr = matrix(item.loc)
        p = item.solid.Center().toTuple()
        world = [1000 * tr[9 + i] + sum(p[j] * tr[3 * j + i] for j in range(3)) for i in range(3)]
        assert world == pytest.approx(item.placed.Center().toTuple(), abs=1e-4)
        assert tr[12:] == [1, 0, 0, 0]


def test_editable_dimensions_round_trip(tmp_path):
    from shutil import which

    import ezdxf
    from reportlab.pdfgen.canvas import Canvas

    from homemate.cad.dwg import convert
    from homemate.cad.sheet import Sheet, register_fonts

    pdf = Canvas(str(tmp_path / "drawing.pdf"))
    sheet = Sheet(pdf, register_fonts(None), 1, 2, "TEST", "检查", "TEST")
    sheet.dim((0, 0), (30, 40), 80, "aligned")
    sheet.dim((0, 0), (30, 40), 100, "z")
    path = tmp_path / "drawing.dxf"
    sheet.finish(path)
    pdf.save()
    doc = ezdxf.readfile(path)
    assert doc.units == ezdxf.units.MM
    dims = doc.modelspace().query("DIMENSION")
    assert [d.get_measurement() for d in dims] == pytest.approx([50, 40])
    if which("dxf2dwg") and which("dwg2dxf"):
        convert(path)
        assert path.with_suffix(".dwg").read_bytes()[:6] == b"AC1015"

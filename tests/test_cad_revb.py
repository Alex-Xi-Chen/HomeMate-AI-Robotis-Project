"""Optional dimensional checks for the mechanical review package."""

from collections import Counter
from math import pi

import pytest

pytest.importorskip("cadquery")
pytest.importorskip("ezdxf")
pytest.importorskip("reportlab")
openpyxl = pytest.importorskip("openpyxl")

from homemate.cad.export import check_interference
from homemate.cad.revb.arm import AXES
from homemate.cad.revb.base import wheel
from homemate.cad.revb.common import bolts
from homemate.cad.revb.grip import hand
from homemate.cad.revb.loads import CASE, TORQUE, evaluate, gear_screen
from homemate.cad.revb.model import poses, robot
from homemate.cad.revb.schedules import schedules
from homemate.cad.revb.spec import FITS, HAND_FITS, SEATS, clearance, purchase, spacer


@pytest.fixture(scope="module")
def scenes():
    return poses()


@pytest.fixture(scope="module")
def loads(scenes):
    return evaluate(*scenes)


def test_reference_pose_and_component_identity(scenes):
    home, lift = scenes
    assert len(home) == 246 and len(lift) == 248
    assert Counter(p.code for p in home) == Counter(p.code for p in lift if p.group != "REF")
    assert len({p.code for p in lift}) == 65
    assert sum(p.mass for p in lift if p.group == "REF") == pytest.approx(0.4)
    for shape in {p.code: p.solid for p in lift}.values():
        assert shape.isValid() and len(shape.Solids()) == 1
    cup = next(p.placed for p in lift if p.code == "R01")
    pads = [p.placed for p in lift if p.code == "G12"]
    assert len(pads) == 2
    assert pads[0].distance(pads[1]) == pytest.approx(84)
    for pad in pads:
        assert pad.distance(cup) == pytest.approx(0, abs=1e-5)
        assert pad.intersect(cup).Volume() == pytest.approx(0, abs=1e-5)


def test_drive_procurement(scenes):
    home, _ = scenes
    orders = list(purchase(home))
    assert sum(n for _, _, n, codes, _ in orders if codes.startswith(("D", "W01", "G03"))) == 10
    by_code = Counter()
    for _, _, n, codes, _ in orders:
        for code in codes.split(" + "):
            by_code[code] += n
    assert by_code == Counter(p.code for p in home)
    for axis, m in AXES.items():
        assert sum(p.mass for p in home if p.group == axis and p.code.startswith("D")) == pytest.approx(
            m.mass
        )


def test_varying_opening_and_limits():
    for g in (52, 84, 126, 132):
        parts = hand(g)
        a, b = [p.placed for p in parts if p.code == "G12"]
        assert a.distance(b) == pytest.approx(g)
    for g in (51, 133):
        with pytest.raises(ValueError):
            hand(g)
    with pytest.raises(ValueError, match="J5"):
        robot([0, -1.2, 1.5, 0, pi / 2 - 0.3, 0], 84, True)
    with pytest.raises(ValueError, match="Reference object"):
        robot(CASE["LIFT"], 126, True)
    check_interference(hand(52))
    check_interference(hand(132))


def test_wheel_bearing_positions_and_fits():
    check_interference(wheel())
    bearings = [p.placed for p in wheel() if p.code == "W06"]
    assert [b.Center().z for b in bearings] == pytest.approx([105, 126])
    assert clearance(SEATS[1], SEATS[0]) == (-0.017, -0.001)
    assert clearance(SEATS[2], SEATS[3]) == (0, 0.030)
    assert clearance(SEATS[13], SEATS[12]) == (0.020, 0.053)
    assert clearance(HAND_FITS[4], HAND_FITS[3]) == (0.03, 0.058)
    assert spacer(30.15, 1.0, 8.0, 8.0) == 13
    assert spacer(30.13, 0.97, 7.90, 7.94) == 13.17
    with pytest.raises(ValueError):
        spacer(30.17, 1, 8, 8, 0.25)
    assert all(row[2] < row[3] for row in FITS)


def test_estimates_and_speed(loads):
    axes, tips, _, w, g = loads
    assert len(axes) == len(AXES) * len(CASE)
    assert all(r["combined"] < 1 and r["fs"] > 2 and r["util"] < 1 for r in axes)
    for r in axes:
        assert r["Tneed"] < gear_screen(AXES[r["axis"]])[-1]
    shoulder = next(r for r in axes if r["axis"] == "J2" and r["case"] == "REACH")
    assert shoulder["Tneed"] == pytest.approx(36.69, abs=0.02)
    assert min(t["edge"] for t in tips) > 27
    assert w["T"] < 0.981 and w["I"] < 0.75 and w["rpm"] > w["rpm_need"]
    assert w["fs"] > 3 and w["stress"] < 100
    assert g["safety"] > 2.5 and g["Fa"] < 30 and g["I"] < 0.1875
    assert g["close_s"] == pytest.approx(6.31, abs=0.01)


def test_fasteners_and_inspection(scenes, loads, tmp_path):
    h, _ = scenes
    rows = loads[2]
    assert Counter(p.group for p in h if p.code.startswith("S")) == {r["group"]: r["n"] for r in rows}
    assert len(TORQUE) == 23 and sum(r["n"] for r in rows) == 161
    assert all(r["proof_use"] < 0.60 and r["slip_use"] < 0.40 for r in rows)
    assert all(r["fmin"] > r["extra"] for r in rows)
    with pytest.raises(ValueError, match="overlong"):
        list(bolts("bad", [(0, 0)], 3, 10, 0, 6, 3, "fixture"))
    schedules(tmp_path, h, loads)
    wb = openpyxl.load_workbook(tmp_path / "HM-B-Spec.xlsx")
    assert len(wb.worksheets) == 9
    sheet = wb["首件检验"]
    assert sheet.max_row == 48
    assert all(sheet[f"H{i}"].data_type == "f" for i in range(2, 49))
    wb.close()

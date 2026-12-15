"""Optional DWG export using GNU LibreDWG 0.15, with a DXF round-trip test."""

import math
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import ezdxf


def check_dwg(source: Path, returned: Path):
    orig, copy = map(ezdxf.readfile, (source, returned))
    audit = copy.audit()
    if audit.errors or audit.fixes or copy.units != orig.units:
        raise ValueError(f"Incorrect units or failed DWG audit for {source}")
    fields = {
        "LINE": ("start", "end"),
        "CIRCLE": ("center", "radius"),
        "ARC": ("center", "radius", "start_angle", "end_angle"),
        "TEXT": ("insert", "height"),
        "DIMENSION": ("defpoint2", "defpoint3"),
    }
    for a, b in zip(orig.modelspace(), copy.modelspace(), strict=True):
        kind = a.dxftype()
        if kind != b.dxftype() or a.dxf.layer != b.dxf.layer:
            raise ValueError(f"DWG entity mismatch at {a}")
        for field in fields[kind]:
            x, y = getattr(a.dxf, field), getattr(b.dxf, field)
            equal = math.isclose(x, y, abs_tol=1e-6) if isinstance(x, float) else x.isclose(y, abs_tol=1e-6)
            if not equal:
                raise ValueError(f"DWG changed {a}.{field}")
        if kind == "TEXT" and a.dxf.text != b.dxf.text:
            raise ValueError(f"DWG annotation mismatch at {a}")
        if kind == "DIMENSION":

            def annotation(dimension):
                return next(e for e in dimension.virtual_entities() if e.dxftype() == "MTEXT")

            first, second = annotation(a), annotation(b)
            if (
                abs(a.get_measurement() - b.get_measurement()) > 1e-5
                or first.text != second.text
                or abs(math.remainder(first.get_rotation() - second.get_rotation(), 360)) > 1e-6
            ):
                raise ValueError(f"DWG dimension mismatch at {a}")
    count = len(copy.modelspace().query("DIMENSION"))
    print(f"{source.stem}: {len(copy.modelspace())} entities, {count} dimensions verified")


def convert(source: Path):
    with TemporaryDirectory() as temp:
        temp = Path(temp)
        # LibreDWG sets the entity type on AcDbRotatedDimension. Send
        # the angle (group 50) after that marker in its private input,
        # otherwise non-horizontal dimensions may revert to 0 degrees.
        text = source.read_text(encoding="ascii")
        text = re.sub(r"( 50\n[^\n]+\n)(100\nAcDbRotatedDimension\n)", r"\2\1", text)
        (temp / "input.dxf").write_text(text, encoding="ascii")
        for args in (
            ["dxf2dwg", "--as", "r2000", "input.dxf"],
            ["dwg2dxf", "-o", "returned.dxf", "input.dwg"],
        ):
            subprocess.run(args, cwd=temp, check=True)
        check_dwg(source, temp / "returned.dxf")
        source.with_suffix(".dwg").write_bytes((temp / "input.dwg").read_bytes())

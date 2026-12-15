"""Cross-check the KiCad project, netlist, assembly and drill files (Python 3)."""

import argparse
import csv
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
FAB = BASE / "fabrication"
BOARD = BASE / "HM-ENC4.kicad_pcb"
SCH = BASE / "HM-ENC4.kicad_sch"


def check_netlist(path):
    project = ET.parse(path)
    pins = {}
    nets = project.findall("nets/net")
    for net in nets:
        for node in net.findall("node"):
            key = (node.get("ref"), int(node.get("pin")))
            assert key not in pins
            pins[key] = net.get("name").lstrip("/")
    assert len(nets) == 38 and len(pins) == 177

    def component(ref, *values):
        actual = tuple(pins[(ref, num)] for num in range(1, len(values) + 1))
        assert actual == values, (ref, actual, values)

    names = ("WL", "WR", "GL", "GR")
    component(
        "J5",
        "V5_IN",
        "GND",
        "WL_B",
        "GND",
        "WL_A",
        "GND",
        "WR_B",
        "GND",
        "WR_A",
        "GND",
        "GL_B",
        "GND",
        "GL_A",
        "GND",
        "GR_B",
        "GND",
        "GR_A",
        "GND",
        "V3V3",
        "GND",
    )
    for i, tag in enumerate(names, 1):
        a, b = tag + "_A", tag + "_B"
        component(f"J{i}", "GND", b + "_EXT", a + "_EXT", "V5_ENC")
        component(f"D{i}", b + "_EXT", a + "_EXT", "GND")
        component(f"U{i}", b + "_F", "GND", a + "_F", a + "_Y", "V3V3", b + "_Y")
        component(f"C{i + 8}", "V3V3", "GND")
        component(f"C{i + 12}", "V5_ENC", "GND")
        for n, channel in enumerate((b, a), 2 * i - 1):
            component(f"R{n}", channel + "_EXT", channel + "_F")
            component(f"R{8 + n}", channel + "_F", "GND")
            component(f"C{n}", channel + "_F", "GND")
            component(f"R{16 + n}", channel + "_Y", channel)
            component(f"TP{n}", channel)
    component("F1", "V5_IN", "V5_ENC")
    component("TP11", "GND")
    for j, rail in enumerate(("V5_ENC", "V3V3")):
        component(f"C{17 + j}", rail, "GND")
        component(f"R{25 + j}", rail, f"LED{1 + j}")
        component(f"D{5 + j}", "GND", f"LED{1 + j}")
        component(f"TP{9 + j}", rail)
    print("Pin map OK: 38 nets, 177 pins, 4 B/A pairs")


def check_drills(suffix, expected):
    tools = {}
    used = Counter()
    for line in (FAB / f"HM-ENC4-{suffix}.drl").read_text().splitlines():
        if line.startswith("T") and "C" in line:
            t, diameter = line.split("C")
            tools[t] = float(diameter)
        elif line.startswith("T"):
            tool = line
        elif line.startswith("X"):
            used[tools[tool]] += 1
    assert used == expected, used
    print(suffix, "drills (mm, hits)", dict(used))


def check_files():
    check_drills("PTH", {0.35: 29, 0.95: 16, 1.10: 20})
    check_drills("NPTH", {3.2: 4})
    layers = list(FAB.glob("*.gbr"))
    assert len(layers) == 8
    for layer in layers:
        assert layer.read_bytes().strip().endswith(b"M02*")
    edge = (FAB / "HM-ENC4-Edge_Cuts.gbr").read_text()
    corners = re.findall(r"X(-?\d+)Y(-?\d+)D0[12]", edge)
    assert len(corners) == 16 and all(n == 2 for n in Counter(corners).values())
    x, y = (list(map(int, coords)) for coords in zip(*corners))
    assert max(x) - min(x) == 78000000 and max(y) - min(y) == 80000000
    with (BASE / "assembly/HM-ENC4-pos.csv").open(encoding="utf8") as f:
        parts = list(csv.DictReader(f))
    assert len(parts) == 55 and all(p["Side"] == "top" for p in parts)
    with (BASE / "assembly/BOM.csv").open(encoding="utf-8-sig") as f:
        bom = list(csv.reader(f))[1:]
    assert sum(int(r[1]) for r in bom) == 60
    assert {p["Ref"] for p in parts} | {f"J{i}" for i in range(1, 6)} == {
        ref for row in bom for ref in row[0].split()
    }
    print("8 Gerbers, 78 x 80 mm, 55 SMD + 5 THT")


def main():
    if not __debug__:
        raise RuntimeError("Do not disable assertions with -O")
    p = argparse.ArgumentParser()
    p.add_argument("--kicad", action="store_true", help="rerun KiCad 9 ERC and DRC")
    args = p.parse_args()
    check_files()
    check_netlist(HERE / "netlist.xml")
    if args.kicad:
        with tempfile.TemporaryDirectory() as tmp:
            for section, task, file, options in [
                ("sch", "erc", SCH, []),
                ("pcb", "drc", BOARD, ["--all-track-errors", "--schematic-parity"]),
            ]:
                subprocess.run(
                    [
                        "kicad-cli",
                        section,
                        task,
                        "--exit-code-violations",
                        "--severity-all",
                        *options,
                        "-o",
                        str(Path(tmp) / task),
                        str(file),
                    ],
                    check=True,
                )
            xml = Path(tmp) / "readback.xml"
            subprocess.run(
                [
                    "kicad-cli",
                    "sch",
                    "export",
                    "netlist",
                    "--format",
                    "kicadxml",
                    "-o",
                    str(xml),
                    str(SCH),
                ],
                check=True,
            )
            check_netlist(xml)


if __name__ == "__main__":
    main()

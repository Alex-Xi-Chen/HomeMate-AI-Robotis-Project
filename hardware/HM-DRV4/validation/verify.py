"""Verify the netlist, cable pinout, assembly, Gerbers and interlock model."""

import argparse
import csv
import json
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
MCU = BASE.parent / "HM-H743"
FAB = BASE / "fabrication"


def xml(path):
    root = ET.parse(path)
    values = {
        c.get("ref"): (
            c.findtext("value"),
            c.findtext("footprint"),
            c.findtext("fields/field[@name='MPN']"),
        )
        for c in root.findall("components/comp")
    }
    pins = {
        (node.get("ref"), node.get("pin")): net.get("name").lstrip("/")
        for net in root.findall("nets/net")
        for node in net.findall("node")
    }
    return pins, values


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def electrical(pins, values):
    def check(ref, *nets, value=None):
        if value is not None:
            assert values[ref][0] == value, ref
        for i, net in enumerate(nets, 1):
            actual = pins[ref, str(i)]
            if net is None:
                assert actual.startswith("unconnected-"), ref
            else:
                assert actual == net, (ref, i, actual, net)

    v, g, p, r = "+3V3", "GND", "CLR_PWR_N", "CLR_RUN_N"
    axes = ("WL", "WR", "GL", "GR")
    host, _ = xml(MCU / "validation/netlist.xml")
    for i, axis in enumerate(axes):
        a = axis + "_"
        vm = "VM24" if i < 2 else "VM12"
        check("J" + str(i + 6), g, a + "PWM", a + "DIR", a + "EN")
        check("J" + str(i + 11), a + "OUT1", a + "OUT2")
        check(
            "U" + str(i + 1),
            a + "PWM",
            a + "DIR",
            a + "WAKE",
            r,
            a + "VREF",
            a + "IP",
            None,
            a + "OUT1",
            g,
            a + "OUT2",
            vm,
            a + "VCP",
            a + "CPH",
            a + "CPL",
            g,
            g,
            g,
            value="DRV8874PWP",
        )
        for j, (src, dst, val) in enumerate(
            [
                (a + "EN", g, "10k"),
                (v, a + "VREF", "10k"),
                (a + "VREF", g, "10k"),
                (a + "IP", g, "1k80" if i < 2 else "8k20"),
                (a + "IP", a + "FILT", "47k"),
                (a + "BUF", a + "MON", "1k"),
            ]
        ):
            check(f"R{21 + i * 6 + j}", src, dst, value=val)
        for j, (src, dst, val) in enumerate(
            [
                (a + "VREF", g, "100n"),
                (a + "FILT", g, "1uF"),
                (a + "CPL", a + "CPH", "22n"),
                (a + "VCP", vm, "100n"),
                (vm, g, "100n"),
                (vm, g, "1u"),
                (vm, g, "100u 50V"),
            ]
        ):
            check(f"C{14 + i * 7 + j}", src, dst, value=val)
    check(
        "U13",
        "WL_BUF",
        "WL_BUF",
        "WL_FILT",
        v,
        "WR_FILT",
        "WR_BUF",
        "WR_BUF",
        "GL_BUF",
        "GL_BUF",
        "GL_FILT",
        g,
        "GR_FILT",
        "GR_BUF",
        "GR_BUF",
    )
    check(
        "U14",
        r,
        r,
        v,
        "WL_BUF",
        "VTH",
        "WR_BUF",
        "VTH",
        "GL_BUF",
        "VTH",
        "GR_BUF",
        "VTH",
        g,
        r,
        r,
    )
    check("R19", v, "VTH", value="22k")
    check("R20", "VTH", g, value="10k")
    check("J10", g, "WL_MON", "WR_MON", "GL_MON", "GR_MON")
    for i, bus in enumerate(["24", "12"], 1):
        check("J" + str(i), "RAW" + bus, g)
        check("F" + str(i), "RAW" + bus, "F" + bus, value="5A" if i == 1 else "2A")
        check("D" + str(i), "VM" + bus, g, value="SMCJ24A" if i == 1 else "SMCJ13A")
        check("R" + str(i), "VM" + bus, g, value="3k3" if i == 1 else "1k")
        assert {n: pins["K" + str(i), n] for n in ["A1", "A2", "13", "14"]} == {
            "A1": "STOP24",
            "A2": "COIL_LO",
            "13": "F" + bus,
            "14": "VM" + bus,
        }
    check("F3", "F24", "STOP_SRC", value="250mA")
    check("J3", "STOP_SRC", "STOP24")
    check("D3", "STOP24", "COIL_LO")
    check("Q1", "BASE", g, "COIL_LO")
    check("R3", "ARM_PWR", "BASE", value="680")
    check("R4", "BASE", g, value="47k")
    check("R5", "ARM_PWR", "DRIVE_OK", value="220")
    check("R6", "ARM_RUN", "DRIVER_FAULT_N", value="220")
    check("R7", "RESET_BTN", "KEY_RC", value="470")
    check("R8", "KEY_RC", g, value="47k")
    check("C1", "KEY_RC", g, value="220n")
    check("R9", v, p, value="10k")
    check("R10", v, r, value="10k")
    check("J4", g, "DRIVE_OK", "DRIVER_FAULT_N")
    check("J5", v, "RESET_BTN")
    check(
        "U5",
        "PWR_CLEAR_N",
        v,
        "CLOCK",
        v,
        "ARM_PWR",
        None,
        g,
        None,
        "ARM_RUN",
        v,
        "CLOCK",
        v,
        "RUN_CLEAR_N",
        v,
    )
    check("U6", p, "CLOCK", r, g, "RUN_CLEAR_N", "KEY_RC", "PWR_CLEAR_N", v)
    check(
        "U7",
        "WL_EN",
        "ARM_RUN",
        "WL_WAKE",
        "WR_EN",
        "ARM_RUN",
        "WR_WAKE",
        g,
        "GL_WAKE",
        "ARM_RUN",
        "GL_EN",
        "GR_WAKE",
        "ARM_RUN",
        "GR_EN",
        v,
    )
    for i, bus in enumerate(["STOP24", "F12", "VM24", "VM12"]):
        sense = f"S{i + 1}"
        check(
            f"U{8 + i}", p if i < 2 else r, g, v if i < 2 else "ARM_PWR", None, sense, v
        )
        check(f"R{11 + i * 2}", bus, sense, value="22k" if i % 2 else "47k")
        check(f"R{12 + i * 2}", sense, g, value="1k")
    check("U12", "F12", None, g, g, v)
    assert {key for key, n in pins.items() if n == "STOP24"} == {
        ("K1", "A1"),
        ("K2", "A1"),
        ("R11", "1"),
        ("D3", "1"),
        ("J3", "2"),
    }
    table = rows(BASE / "interfaces.csv")
    assert {(row["Connector"], row["Pin"]): row["Signal"] for row in table} == {
        key: n for key, n in pins.items() if key[0].startswith("J")
    }
    pair_count = 0
    for (ref, pin), n in pins.items():
        if ref in {"J4", "J6", "J7", "J8", "J9"}:
            expected = "DRIVE_EN" if pin == "4" else n
            assert host[ref, pin] == expected
            pair_count += 1
    assert pair_count == 19
    print(
        "PASS: 19 H743 pin pairs and all 14 driver connectors, 4 bridges, monitor, latch and NC loop"
    )


def files(values):
    bom = rows(BASE / "assembly/BOM.csv")
    refs = []
    for row in bom:
        parts = row["位号"].split()
        assert len(parts) == int(row["数量"])
        for ref in parts:
            assert values[ref] == (row["标称值"], row["封装"], row["候选订货号"])
        refs.extend(parts)
    assert len(refs) == len(set(refs)) == 122
    assert set(refs) == {key for key in values if not key.startswith("H")}
    tht = {f"J{i}" for i in range(1, 15)} | {"C20", "C27", "C34", "C41", "K1", "K2"}
    pos = rows(BASE / "assembly/HM-DRV4-pos.csv")
    assert len(pos) == 102 and all(row["Side"] == "top" for row in pos)
    assert {row["Ref"] for row in pos} == set(refs) - tht
    job = json.loads((FAB / "HM-DRV4-job.gbrjob").read_text())
    assert job["GeneralSpecs"]["LayerNumber"] == 4
    layers = list(FAB.glob("*.gbr"))
    assert len(layers) == 10 and {f.name for f in layers} == {
        f["Path"] for f in job["FilesAttributes"]
    }
    assert all(f.read_bytes().strip().endswith(b"M02*") for f in layers)
    edge = (FAB / "HM-DRV4-Edge_Cuts.gbr").read_text()
    corners = re.findall(r"X(-?\d+)Y(-?\d+)D0[12]", edge)
    assert len(corners) == 16 and all(n == 2 for n in Counter(corners).values())
    x, y = [list(map(int, v)) for v in zip(*corners)]
    assert max(x) - min(x) == 170000000 and max(y) - min(y) == 120000000
    for kind, expected in [
        ("PTH", {0.2: 24, 0.3: 186, 0.8: 8, 1: 24, 1.3: 28}),
        ("NPTH", {3.2: 4}),
    ]:
        tools = {}
        count = Counter()
        for line in (FAB / f"HM-DRV4-{kind}.drl").read_text().splitlines():
            if re.fullmatch(r"T\d+C[\d.]+", line):
                t, size = line.split("C")
                tools[t] = float(size)
            elif re.fullmatch(r"T\d+", line):
                tool = tools[line]
            elif line.startswith("X"):
                count[tool] += 1
        assert count == expected, count
        print(kind, dict(count))
    print("PASS: 170 x 120 mm, 4 copper layers, 10 Gerbers, 102 SMD and 20 THT parts")


def main():
    if not __debug__:
        raise RuntimeError("Do not disable Python assertions")
    ap = argparse.ArgumentParser()
    ap.add_argument("--kicad", action="store_true")
    args = ap.parse_args()
    pins, values = xml(HERE / "netlist.xml")
    electrical(pins, values)
    files(values)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fw = MCU / "firmware"
        binary = tmp / "test"
        subprocess.run(
            [
                "cc",
                "-std=c99",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-pedantic",
                "-I",
                fw,
                HERE / "interlock.c",
                fw / "control.c",
                "-o",
                binary,
            ],
            check=True,
        )
        subprocess.run([binary], check=True)
        if args.kicad:
            for mode, task, suffix, flags in [
                ("sch", "erc", "sch", []),
                ("pcb", "drc", "pcb", ["--all-track-errors", "--schematic-parity"]),
            ]:
                subprocess.run(
                    [
                        "kicad-cli",
                        mode,
                        task,
                        "--severity-all",
                        "--exit-code-violations",
                        *flags,
                        "-o",
                        tmp / task,
                        BASE / ("HM-DRV4.kicad_" + suffix),
                    ],
                    check=True,
                )
            subprocess.run(
                [
                    "kicad-cli",
                    "sch",
                    "export",
                    "netlist",
                    "--format",
                    "kicadxml",
                    "-o",
                    tmp / "net.xml",
                    BASE / "HM-DRV4.kicad_sch",
                ],
                check=True,
            )
            assert xml(tmp / "net.xml") == (pins, values)
            print("PASS: KiCad ERC, DRC, schematic parity and fresh XML readback")


if __name__ == "__main__":
    main()

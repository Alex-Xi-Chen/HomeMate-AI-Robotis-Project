"""Cross-check the schematic, both ends of IDC20, and manufacturing exports."""

import argparse
import csv
import json
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
ENC4 = BASE.parent / "HM-ENC4"
FAB = BASE / "fabrication"


def read_xml(path):
    tree = ET.parse(path)
    pins = {}
    for net in tree.findall("nets/net"):
        for node in net.findall("node"):
            key = node.get("ref"), int(node.get("pin"))
            assert key not in pins, key
            pins[key] = net.get("name").lstrip("/")
    return pins


def compare_pins(pins, enc):
    active = {k: v for k, v in pins.items() if not v.startswith("unconnected-")}
    assert len(pins) == 249 and len(active) == 194 and len(set(active.values())) == 44

    def component(ref, *names):
        actual = tuple(pins[ref, i] for i in range(1, len(names) + 1))
        assert actual == names, (ref, actual, names)

    component("U2", "GND", "+3V3", "+5V")
    component("U3", "DRIVE_OK", "GND", "DRIVER_FAULT_N", "DRIVE_EN", "+3V3", "EN_REQ")
    for i in (10, 19, 26, 49, 74, 99):
        assert pins["U1", i] == "GND"
    for i in (6, 11, 20, 21, 27, 50, 75, 100):
        assert pins["U1", i] == "+3V3"
    for i, pad in enumerate((48, 73), 1):
        net = "VCAP" + str(i)
        assert pins["U1", pad] == net and list(pins.values()).count(net) == 2
        component("C" + str(i + 4), net, "GND")
    component("R1", "BOOT0", "GND")
    component("R2", "NRST", "+3V3")
    for i, sig in enumerate(["EN_REQ", "DRIVE_OK", "DRIVER_FAULT_N", "DRIVE_EN"], 3):
        component(f"R{i}", sig, "GND")
    for i, sig in enumerate(["GL_HOME", "GR_HOME", "GL_END", "GR_END"], 7):
        component(f"R{i}", sig, "+3V3")
    for i, tag in enumerate(("WL", "WR", "GL", "GR")):
        component(f"R{11 + i * 3}", tag + "_PWM_MCU", tag + "_PWM")
        component(f"R{12 + i * 3}", tag + "_DIR_MCU", tag + "_DIR")
        component(f"R{13 + i * 3}", tag + "_PWM", "GND")
        component(f"J{6 + i}", "GND", tag + "_PWM", tag + "_DIR", "DRIVE_EN")
    component("R23", "ROS_TX_MCU", "ROS_TX")
    component("R24", "ROS_RX", "+3V3")
    # LQFP100, ST DS12110 Rev 11 Fig.5. Independent of the KiCad symbol.
    port = {
        "PA0": 22,
        "PA1": 23,
        "PA6": 30,
        "PA7": 31,
        "PB6": 92,
        "PB7": 93,
        "PE9": 39,
        "PE11": 41,
        "PC0": 15,
        "PC1": 16,
        "PC4": 32,
        "PC5": 33,
        "PC6": 63,
        "PC7": 64,
        "PC8": 65,
        "PC9": 66,
        "PD0": 81,
        "PD1": 82,
        "PD2": 83,
        "PD3": 84,
        "PD4": 85,
        "PD5": 86,
        "PD6": 87,
        "PD8": 55,
        "PD9": 56,
        "PA13": 72,
        "PA14": 76,
        "NRST": 14,
    }
    used = set()
    rails = {"ENC_5V": "+5V", "ENC_3V3": "+3V3", "SWD_VREF": "+3V3"}
    with (BASE / "interfaces.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            contact = row["Connector"], int(row["Pin"])
            sig = row["Signal"]
            assert contact not in used and pins[contact] == rails.get(sig, sig), row
            used.add(contact)
            pad = row["STM32H743"]
            if pad in ("GROUND", "LOGIC", "EXTERNAL"):
                continue
            if sig.endswith(("_PWM", "_DIR")) or sig == "ROS_TX":
                sig += "_MCU"
            if sig == "DRIVE_EN":
                sig = "EN_REQ"
            assert pins["U1", port[pad]] == sig, row
    assert len(used) == 54
    normalized = {"V5_IN": "+5V", "V3V3": "+3V3"}
    for i in range(1, 21):
        remote = enc["J5", i]
        assert pins["J1", i] == normalized.get(remote, remote), i
    print(
        "44 active nets / 194 connected terminals / 55 NC / 54 header contacts / 20 matched IDC pins"
    )


def drills(kind, expected):
    tools = {}
    counts = Counter()
    for line in (FAB / f"HM-H743-{kind}.drl").read_text().splitlines():
        if re.fullmatch(r"T\d+C[\d.]+", line):
            t, d = line.split("C")
            tools[t] = float(d)
        elif re.fullmatch(r"T\d+", line):
            tool = line
        elif line.startswith("X"):
            counts[tools[tool]] += 1
    assert counts == expected, counts
    print(kind, dict(counts))


def check_files():
    drills("PTH", {0.30: 100, 1.0: 34, 1.10: 20})
    drills("NPTH", {3.2: 4})
    job = json.loads((FAB / "HM-H743-job.gbrjob").read_text())
    assert job["GeneralSpecs"]["LayerNumber"] == 4
    layers = list(FAB.glob("*.gbr"))
    assert len(layers) == 10 and {l.name for l in layers} == {
        f["Path"] for f in job["FilesAttributes"]
    }
    for layer in layers:
        assert layer.read_bytes().strip().endswith(b"M02*")
    edge = (FAB / "HM-H743-Edge_Cuts.gbr").read_text()
    corners = re.findall(r"X(-?\d+)Y(-?\d+)D0[12]", edge)
    assert len(corners) == 16 and all(n == 2 for n in Counter(corners).values())
    x, y = (list(map(int, v)) for v in zip(*corners))
    assert max(x) - min(x) == 100000000 and max(y) - min(y) == 80000000
    with (BASE / "assembly/HM-H743-pos.csv").open() as f:
        pos = list(csv.DictReader(f))
    assert len(pos) == 46 and all(row["Side"] == "top" for row in pos)
    with (BASE / "assembly/BOM.csv").open(encoding="utf-8-sig") as f:
        bom = list(csv.reader(f))[1:]
    assert all(len(row[0].split()) == int(row[1]) for row in bom)
    assert sum(int(row[1]) for row in bom) == 56
    assert {row["Ref"] for row in pos} | {f"J{i}" for i in range(1, 11)} == {
        ref for row in bom for ref in row[0].split()
    }
    print("10 Gerbers, 100 x 80 mm, 46 SMD + 10 THT")


def main():
    if not __debug__:
        raise RuntimeError("Assertions required")
    p = argparse.ArgumentParser()
    p.add_argument(
        "--kicad",
        action="store_true",
        help="verify both KiCad projects and regenerate both netlists",
    )
    args = p.parse_args()
    check_files()
    pins = read_xml(HERE / "netlist.xml")
    enc = read_xml(ENC4 / "validation/netlist.xml")
    compare_pins(pins, enc)
    if args.kicad:
        with tempfile.TemporaryDirectory() as tmp:
            for folder, expected in ((BASE, pins), (ENC4, enc)):
                stem = folder / folder.name
                for section, task, file, opts in [
                    ("sch", "erc", stem.with_suffix(".kicad_sch"), []),
                    (
                        "pcb",
                        "drc",
                        stem.with_suffix(".kicad_pcb"),
                        ["--all-track-errors", "--schematic-parity"],
                    ),
                ]:
                    subprocess.run(
                        [
                            "kicad-cli",
                            section,
                            task,
                            "--severity-all",
                            "--exit-code-violations",
                            *opts,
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
                        str(stem.with_suffix(".kicad_sch")),
                    ],
                    check=True,
                )
                assert read_xml(xml) == expected, folder.name
                print(folder.name, "ERC, DRC, schematic parity and XML readback passed")


if __name__ == "__main__":
    main()

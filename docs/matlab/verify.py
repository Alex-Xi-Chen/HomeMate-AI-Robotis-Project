"""Recalculate the main metrics and check the native release without MATLAB."""

import csv
import math
from io import TextIOWrapper
from math import cos, sin
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
LOADS = (0, 0.16, 0.4)
NAMES = ("PID", "LQR", "MPC")
STEPS = 2160
DT = 0.005


def table(z, name, n, width):
    with z.open(name) as stream:
        rows = csv.reader(TextIOWrapper(stream, encoding="utf-8"))
        assert len(next(rows)) == width
        values = [list(map(float, row)) for row in rows]
    assert len(values) == n and all(
        len(row) == width and all(map(math.isfinite, row)) for row in values
    ), name
    return values


def close(a, b, atol=1e-7):
    if not math.isclose(a, b, rel_tol=1e-8, abs_tol=atol):
        raise ValueError(f"Mismatch {a} vs {b}")


def tcp(q):
    # Independent physical-axis calculation for the on-axis gripper centre.
    # A rotation at the last joint changes orientation only.
    pan, shoulder, elbow, roll, pitch, _ = q
    angle = shoulder + elbow
    reach = 0.32 - 0.152 * sin(pitch)
    x = 0.34 * cos(shoulder) + reach * cos(angle) - 0.152 * sin(angle) * cos(roll) * cos(pitch)
    y = 0.152 * sin(roll) * cos(pitch)
    z = (
        0.394
        - 0.34 * sin(shoulder)
        - reach * sin(angle)
        - 0.152 * cos(angle) * cos(roll) * cos(pitch)
    )
    return (cos(pan) * x - sin(pan) * y, sin(pan) * x + cos(pan) * y, z)


def rms(values):
    return math.sqrt(math.fsum(x * x for x in values) / len(values))


def experiments(z):
    metrics = table(z, "metrics.csv", 9, 11)
    matched = table(z, "matched.csv", 9, 7)
    sim = table(z, "simulink.csv", 9 * 43, 4)
    assert [r[:3] for r in sim] == [
        [m, kg, c] for kg in LOADS for m in range(1, 4) for c in range(1, 44)
    ]
    assert all(0 <= r[3] < 1e-6 for r in sim)
    for i, kg in enumerate(LOADS, 1):
        ref = table(z, f"inverse_{i}.csv", STEPS + 1, 25)
        paired = table(z, f"matched_errors_{i}.csv", STEPS + 1, 4)
        for j, method in enumerate(NAMES, 1):
            rows = table(z, f"{method}_{i}.csv", STEPS + 1, 48)
            a, b = metrics[(i - 1) * 3 + j - 1], matched[(i - 1) * 3 + j - 1]
            assert a[:2] == b[:2] == [j, kg]
            err = []
            for k, row in enumerate(rows):
                assert row[0] == ref[k][0] == paired[k][0]
                close(row[0], k * DT)
                xyz = tcp(row[1:7])
                close(math.dist(xyz, row[44:47]), 0, 1e-9)
                e = 1000 * math.dist(xyz, tcp(ref[k][1:7]))
                close(e, row[-1])
                err.append(e)
                assert max(map(abs, row[31:37])) <= 48 and row[43] in (0, 1)
                assert paired[k][j] >= 0
            close(a[2], rms(err))
            close(a[3], max(err))
            close(
                a[4],
                math.degrees(rms([r[k] - s[k] for r, s in zip(rows, ref) for k in range(1, 7)])),
            )
            close(a[5], max(abs(r[14]) for r in rows))
            close(a[8], sum(r[43] for r in rows))
            close(a[9], max(e for r, e in zip(rows, err) if 4.45 <= r[0] <= 5.45))
            close(a[10], max(abs(v) for r in rows for v in r[7:13]))
            assert a[10] <= 1.6 and 0 < a[6] <= 1
            close(b[2], rms([r[j] for r in paired]))
            close(b[3], max(r[j] for r in paired))
            close(b[6], max(r[j] for r in paired if r[0] < 4.45))


def check_kit():
    # The demo runs from its extracted folder, with no path back to the repo.
    source = HERE.parents[1] / "matlab"
    with ZipFile(HERE / "HomeMate-demo.zip") as kit, ZipFile(HERE / "traces.zip") as traces:
        assert kit.testzip() is None
        assert kit.read("MPC_3.csv") == traces.read("MPC_3.csv")
        for name in (
            "HomeMateDemo.m",
            "HomeMateServo.slx",
            "Simulink.png",
            "HomeMate-MPC.mp4",
            "HomeMate-MATLAB.pdf",
        ):
            assert kit.read(name) == (HERE / name).read_bytes()
        if source.is_dir():
            for path in [*source.glob("*.m"), *source.glob("parameters/*.csv")]:
                assert (
                    kit.read("matlab/" + path.relative_to(source).as_posix()) == path.read_bytes()
                )


def validate():
    if not __debug__:
        raise RuntimeError("Run without -O to enable the release checks")
    check_kit()
    with ZipFile(HERE / "HomeMateServo.slx") as slx:
        assert slx.testzip() is None and "simulink/modelWorkspace.mxarray" in slx.namelist()
        xml = slx.read("simulink/systems/system_root.xml")
        assert xml.count(b"hm_block") == 3 and b"Trajectory" in xml
    with ZipFile(HERE / "traces.zip") as z:
        assert z.testzip() is None and z.read("engine.txt").startswith(b"MATLAB ")
        assert z.read("octave/engine.txt").startswith(b"GNU Octave ")
        for name in ("checks", "metrics", "matched", "mujoco", "simulink"):
            assert z.read(name + ".csv") == (HERE / (name + ".csv")).read_bytes()
        assert z.read("octave/comparison.csv") == (HERE / "octave.csv").read_bytes()
        checks = table(z, "checks.csv", 4, 7)
        assert max(max(row[1:6]) for row in checks) < 1e-7
        workspace = table(z, "workspace.csv", 16384, 11)
        assert (
            sum(r[4] < 0.01 for r in workspace) == 2529 and sum(r[2] < 0 for r in workspace) == 1538
        )
        for r in workspace:
            close(math.dist(tcp(r[5:]), r[:3]), 0, 1e-9)
        wrist = min(table(z, "singularity.csv", 602, 6), key=lambda r: r[4])
        close(wrist[0], -math.pi / 2)
        assert wrist[4] < 1e-12
        experiments(z)
        for name, width in [("ros2.csv", 4), ("jazzy.csv", 5)]:
            rows = table(z, name, STEPS, width)
            assert all(
                r[0] == i and r[2] > 0 and max(map(abs, r[3:])) < 1e-5
                for i, r in enumerate(rows, 1)
            )
            for row in rows:
                close(row[1], row[0] * DT)
    with (HERE / "octave.csv").open(encoding="utf-8") as file:
        engine = list(csv.DictReader(file))
        assert len(engine) == 20 and all(float(r["max_abs_error"]) < 1e-7 for r in engine)
    with (HERE / "mujoco.csv").open(encoding="utf-8") as file:
        mj = list(csv.DictReader(file))
        assert [(r["method"], float(r["kg"])) for r in mj] == [
            (m, kg) for kg in LOADS for m in NAMES
        ]
        assert all(
            int(r["samples"]) == STEPS + 1
            and float(r["tau_error_Nm"]) < 1e-5
            and float(r["tcp_error_mm"]) < 1e-5
            and float(r["step_q_rad"]) < 1e-7
            and float(r["step_v_rad_s"]) < 1e-6
            for r in mj
        )
    print("OK · 18 个工况，16,384 个采样位形，9 × 43 个 Simulink 通道，两条 ROS 2 链路各 2,160 步")


if __name__ == "__main__":
    validate()

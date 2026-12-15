"""Deterministic integration test of C controller, binary UART and quantized feedback."""

import csv
import json
import math
import sys
from plant import Plant, compile_core, DT
from protocol import command, ARM, RUN, HOME, READY, FAULT


def run(lib, scenario):
    p = Plant(lib, (0.12, 0.28))
    seq = 0

    def send(op, *args):
        nonlocal seq
        seq += 1
        assert p.feed(command(op, seq, p.report[2], *args)) == 1

    send(ARM)
    hits = [None, None]
    for k in range(600):
        if not k % 4:
            send(HOME)
        p.step()
        for j in range(2):
            if p.report[4] & (4 << j) and hits[j] is None:
                hits[j] = k
        if p.report[0] == READY:
            break
    assert p.report[0] == READY and hits[0] < hits[1] and abs(p.report[-1]) == 0
    rows = []
    first = None
    for k in range(1701):
        t = k * DT
        v = (
            0
            if t < 0.5
            else 300
            if t < 3
            else 180
            if t < 5
            else -140
            if scenario == "reverse" and t < 7
            else 0
        )
        wz = 600 if 3 <= t < 5 else 0
        gap = 126 if t < 0.5 else 108 if t < 6 else 118
        if k % 4 == 0 and first is None and not (scenario == "drop" and k >= 400):
            send(RUN, v, wz, gap * 1000)
        rows.append(
            [
                t,
                v,
                sum(p.vel[:2]) / 2,
                wz / 1000,
                (p.vel[1] - p.vel[0]) / 308,
                gap,
                126 - sum(p.q[2:]),
                p.q[2] - p.q[3],
            ]
        )
        if scenario == "inhibit" and k == 400:
            p.ok = False
        p.step(280 <= k < 380, scenario == "jam" and k >= 400)
        rows[-1].extend([*p.u, p.report[3]])
        if p.report[0] == FAULT:
            if first is None:
                first = t
            assert all(v == 0.0 for v in p.u)
    expected = {"jam": 16, "drop": 1, "inhibit": 2}.get(scenario, 0)
    assert p.report[3] == expected, (scenario, p.report)
    if expected:
        if scenario == "drop":
            assert abs(first - 1.98 - 0.15) <= DT + 0.00001
        if scenario == "inhibit":
            assert first == 2
        if scenario == "jam":
            assert 2 < first < 2.6
        return {
            "fault_mask": expected,
            "first_zero_output_s": first,
            "held_off": True,
        }, rows

    def rms(start, stop, i):
        e = [r[i] - r[i - 1] for r in rows if start <= r[0] < stop]
        return math.sqrt(sum(x * x for x in e) / len(e))

    results = {
        "home_edge_steps": hits,
        "speed_rms_mm_s": rms(1, 3, 2),
        "yaw_rms_rad_s": rms(3.5, 5, 4),
        "peak_skew_mm": max(abs(r[7]) for r in rows),
        "gap_at_5_9_mm": rows[1180][6],
        "gap_at_8_5_mm": rows[-1][6],
        "speed_at_6_5_mm_s": rows[1300][2],
    }
    assert results["speed_rms_mm_s"] < 20 and results["yaw_rms_rad_s"] < 0.025
    assert (
        results["peak_skew_mm"] < 0.1
        and abs(rows[-1][6] - 118) < 0.1
        and abs(rows[1180][6] - 108) < 0.1
    )
    if scenario == "reverse":
        assert abs(rows[1300][2] + 140) < 10
    return results, rows


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    lib = compile_core()
    output = {}
    for scenario in ["normal", "reverse", "drop", "jam", "inhibit"]:
        output[scenario], rows = run(lib, scenario)
        if len(sys.argv) > 1 and scenario == "normal":
            with open(sys.argv[1], "w", newline="") as f:
                w = csv.writer(f, lineterminator="\n")
                w.writerow(
                    "time_s,cmd_mm_s,speed_mm_s,cmd_rad_s,yaw_rad_s,cmd_gap_mm,gap_mm,skew_mm,u_WL,u_WR,u_GL,u_GR,faults".split(
                        ","
                    )
                )
                w.writerows([[f"{v:.7g}" for v in r] for r in rows])
    print(json.dumps(output, indent=2))

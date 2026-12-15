"""Run the four independent low-voltage proxy simulations. No motor is actuated."""

import argparse
import csv
import itertools
import json
import math
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

BASE = Path(__file__).resolve().parent


def simulate(name, temp, output):
    log = subprocess.run(
        ["ngspice", "-b", str(BASE / (name + ".cir"))],
        cwd=temp,
        check=True,
        capture_output=True,
        text=True,
    )
    if "Error" in log.stdout + log.stderr:
        raise RuntimeError(log.stdout + log.stderr)
    with (temp / (name + ".dat")).open() as f:
        columns = next(f).split()
        rows = [tuple(map(float, row.split())) for row in f if row.strip()]
    assert all(len(row) == len(columns) for row in rows)
    with (output / (name + ".csv")).open("w", newline="") as stream:
        w = csv.writer(stream, lineterminator="\n")
        w.writerow(columns)
        w.writerows(rows)
    return rows


def crossing(rows, index, level, sign):
    for a, b in itertools.pairwise(rows):
        if sign * (a[index] - level) < 0 <= sign * (b[index] - level):
            return a[0] + (b[0] - a[0]) * (level - a[index]) / (b[index] - a[index])
    raise ValueError("no crossing")


def analyze(output):
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as path:
        current, stop, discharge, regen = [
            simulate(name, Path(path), output)
            for name in ("current", "stop", "discharge", "regen")
        ]
    vth = current[0][5]
    vref = current[0][8]
    assert math.isclose(vth, 3.3 * 10 / 32) and math.isclose(vref, 1.65)
    results = {"vref_V": vref, "vth_V": vth}
    for name, col, rip, i, bleed, vm, flag in [
        ("wheel", 1, 1800, 1.8, 3300, 24, 6),
        ("finger", 3, 8200, 0.40, 1000, 12, 7),
    ]:
        k = rip * 0.00045
        tau = (47000 + rip) * 1e-6
        peak = max(row[col] for row in current)
        assert peak < vth and max(row[col + 1] for row in current) > vth
        assert max(row[9 if col == 1 else 10] for row in current) < vref
        trip = crossing(current, flag, 1.65, -1) - 0.010
        predicted = -tau * math.log(1 - vth / (k * i))
        assert abs(trip - predicted) < 0.00006
        decay = crossing(discharge, 1 if col == 1 else 2, 5, -1)
        assert abs(decay - bleed * 202.2e-6 * math.log(vm / 5)) < 1e-5
        # Illustrative supply +/-3%, reference network +/-1%, sense resistor
        # +/-0.1%, gain error envelopes for 1..4 A and 0.4..1 A.
        e = 0.06 if col == 1 else 0.075
        low = vref * 0.97 * 0.99 / (k * 1.001 * (1 + e))
        high = vref * 1.03 * 1.01 / (k * 0.999 * (1 - e))
        results[name] = {
            "gain_V_per_A": round(k, 4),
            "chop_nominal_A": round(vref / k, 4),
            "chop_partial_corners_A": [round(low, 4), round(high, 4)],
            "chop_empty_filter_A": round(vref / k * (1 + rip / 47000), 4),
            "overload_nominal_A": round(vth / k, 4),
            "tau_ms": round(1000 * tau, 3),
            "short_pulse_filter_peak_V": round(peak, 5),
            "sustained_current_A": i,
            "spice_threshold_ms": round(1e3 * trip, 3),
            "analytic_threshold_ms": round(1e3 * predicted, 3),
            "decay_to_5V_ms": round(1e3 * decay, 2),
            "initial_bleed_W": round(vm * vm / bleed, 4),
            "initial_bus_energy_J": round(0.5 * 202.2e-6 * vm * vm, 5),
        }
    results["regen"] = {}
    for name, idx, amp in [("wheel", 1, 4), ("finger", 3, 1)]:
        protected = max(row[idx] for row in regen)
        bare = max(row[idx + 1] for row in regen)
        assert protected < bare
        results["regen"][name] = {
            "injected_current_A": amp,
            "piecewise_tvs_peak_V": round(protected, 3),
            "bare_cap_peak_V": round(bare, 3),
        }
    assert 30 < results["regen"]["wheel"]["piecewise_tvs_peak_V"] < 31
    assert results["regen"]["wheel"]["bare_cap_peak_V"] > 40
    initial = (stop[0][4] + stop[0][5]) * 1000
    assert 33 < initial < 34 and stop[0][3] > 0.405 and stop[-1][3] < 0.405
    assert abs(stop[-1][4]) + abs(stop[-1][5]) < 1e-6
    results["stop"] = {
        "assumed_L_per_coil_H": 2,
        "initial_pair_mA": round(initial, 4),
        "one_coil_to_10pct_ms": round(
            1000 * (crossing(stop, 4, stop[0][4] * 0.1, -1) - 0.010), 3
        ),
        "minimum_STOP24_V": round(min(row[2] for row in stop), 4),
        "minimum_supervisor_sense_V": round(min(row[3] for row in stop), 5),
    }
    (output / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=BASE)
    analyze(ap.parse_args().out)

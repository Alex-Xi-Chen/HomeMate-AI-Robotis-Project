"""Build, solve and check the bolted L01 assembly. All outputs use N, mm and MPa."""

import argparse
import json
from pathlib import Path

import numpy as np

from ..fea.cases import LEVELS, components
from .condense import reduce_model
from .contact import Joint
from .design import WIDTHS, design
from .fatigue import AREAS, PROOF, SPECTRUM, analyze
from .fields import Recovery, mises
from .interface import FACES, LENGTH

STEPS = 8


def interface(joint, state, pre):
    d = joint.data
    force = state.forces[: joint.n].reshape(-1, 3)
    relative = state.relative[: joint.n].reshape(-1, 3)
    pressure = force[:, 2] / d["area"]
    shear = np.linalg.norm(force[:, :2], axis=1) / d["area"]
    open_ = pressure < 1e-7
    limit = (shear >= joint.mu * pressure - 1e-7) & ~open_
    if (
        pressure.min() < -1e-7
        or (shear - joint.mu * pressure).max() > 1e-6
        or (state.forces[joint.n :] > 1e-6).any()
    ):
        raise ValueError("Nonphysical interface forces")
    summary = {
        "axis_mm": np.linalg.norm(state.motion[6:9] - pre.motion[6:9]),
        "tensions_N": (-state.forces[joint.n :]).tolist(),
    }
    start = 0
    for i, face in enumerate(FACES):
        mask = d["side"] == i
        group = slice(start, start + len(face.sites))
        tension = -state.forces[joint.n :][group]
        summary[face.group] = {
            "area_mm2": d["area"][mask].sum(),
            "pressure_MPa": pressure[mask].max(),
            "normal_N": force[mask, 2].sum(),
            "open_fraction": d["area"][mask & open_].sum() / d["area"][mask].sum(),
            "limit_fraction": d["area"][mask & limit].sum() / d["area"][mask].sum(),
            "opening_um": 1000 * max(0.0, relative[mask, 2].max()),
            "min_N": tension.min(),
            "max_N": tension.max(),
            "proof_use": (tension / AREAS[group]).max() / PROOF,
            "bearing_MPa": (tension / d["bearing"][group]).max(),
        }
        start += len(face.sites)
    return summary, np.column_stack((pressure, shear, relative[:, 2], open_, limit))


def history(joint, steps, full):
    """Independent branches from a common HOME, each with its own friction history."""
    d = joint.data
    pre = joint.install()
    audit = [pre]

    def go(start, name):
        path = joint.ramp(start, d[name], steps)
        audit.extend(path)
        return path[-1]

    home = go(pre, "HOME")
    states = {"PRE": pre, "HOME": home}
    cycles = {}
    drift = {}
    for name in SPECTRUM if full else ["REACH"]:
        start = home
        for i in range(3 if full else 1):
            peak = go(start, name)
            if i == 0:
                states[name] = peak
            if full:
                end = go(peak, "HOME")
                cycles[name] = [start, peak, end]
                drift[name] = {
                    "axis_um": 1000 * np.linalg.norm(end.motion[6:9] - start.motion[6:9]),
                    "bolt_N": abs(end.forces[joint.n :] - start.forces[joint.n :]).max(),
                }
                start = end
    stats = {
        "steps": steps,
        "states": len(audit),
        "max_iterations": max(s.iterations for s in audit),
        "max_residual_N": max(s.residual for s in audit),
        "cycle_3_drift": drift,
    }
    return states, cycles, stats


def run(directory, full=True):
    with np.load(directory / "model.npz") as data:
        d = dict(data)
    rec = Recovery(d, directory)
    j = Joint(d)
    states, cycles, stats = history(j, STEPS, full)
    result = {
        "name": directory.name,
        "mass_g": float(d["mass_g"]),
        "elements": rec.basis.nelems,
        "nodes": int(rec.basis.N),
        "cells": len(d["area"]),
        "quality": float(d["quality"]),
        "volume_error": float(d["volume_error"]),
        "solver": stats,
        "cases": {},
    }
    pre = states["PRE"]
    u0, s0, _ = rec.field(pre)
    fields = {
        "xyz": rec.xyz,
        "tet": rec.basis.element_dofs.T,
        "U0": u0,
        "side": d["side"],
        "area": d["area"],
        "centers": d["centers"],
    }
    for name, state in states.items():
        row, fields[name + "_contact"] = interface(j, state, pre)
        u, sigma, audit = rec.field(state)
        row.update(rec.metrics(state, pre, u, sigma, u0, s0))
        row.update(audit)
        row["body_N"] = state.load[0]
        row["force_N"] = state.load[1:4].tolist()
        row["moment_Nmm"] = (state.load[4:] * LENGTH).tolist()
        result["cases"][name] = row
        if name == "REACH":
            fields.update(
                U=u - u0,
                total=mises(sigma.mean(axis=1)),
                peak=mises(sigma).max(axis=1),
                increment=mises((sigma - s0).mean(axis=1)),
            )
    if full:
        fatigue, worst, miner = analyze(rec, cycles)
        fields.update(goodman=worst.max(axis=1), miner=miner.max(axis=1))
        result["fatigue"] = fatigue
    np.savez_compressed(directory / "fields.npz", **fields)
    dump(directory / "result.json", result)
    m = result["cases"]["REACH"]
    print(
        directory.name,
        m["axis_mm"],
        m["max_mm"],
        m["increment_p99_MPa"],
        m["total_peak_MPa"],
        result.get("fatigue", {}).get("goodman_MPa"),
        flush=True,
    )


def sensitivity(directory):
    with np.load(directory / "model.npz") as data:
        d = dict(data)
    results = {}
    for label, parameters in [
        ("nominal", {}),
        ("K16", {"torque_factor": 0.16}),
        ("K24", {"torque_factor": 0.24}),
        ("mu10", {"mu": 0.10}),
        ("mu18", {"mu": 0.18}),
        ("soft", {"normal": 10000.0, "shear": 3000.0}),
        ("stiff", {"normal": 40000.0, "shear": 12000.0}),
        ("steps16", {}),
    ]:
        j = Joint(d, **parameters)
        states, _, stats = history(j, 16 if label == "steps16" else STEPS, False)
        row, _ = interface(j, states["REACH"], states["PRE"])
        results[label] = dict(row, solver=stats, parameters=parameters)
        print(directory.name, label, row["axis_mm"], flush=True)
    dump(directory / "sensitivity.json", results)


def dump(target, result):
    target.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="+", choices=tuple(WIDTHS))
    parser.add_argument("--level", choices=tuple(LEVELS), default="extra")
    parser.add_argument("--refine", type=int, choices=(1, 2), default=1)
    parser.add_argument("--out", type=Path, default=Path("runs/shoulder"))
    parser.add_argument(
        "--post-only",
        action="store_true",
        help="Reuse a matching local condensation cache",
    )
    parser.add_argument("--sensitivity", action="store_true")
    parser.add_argument("--reach-only", action="store_true")
    args = parser.parse_args()
    if not args.post_only:
        ref = components(["L01"])["L01"]
    for name in args.names:
        target = args.out / (f"{name}-{args.level}" + ("-r2" if args.refine == 2 else ""))
        if not args.post_only:
            reduce_model(design(ref, name), args.level, target, args.refine)
        run(target, not args.reach_only)
        if args.sensitivity:
            sensitivity(target)


if __name__ == "__main__":
    main()

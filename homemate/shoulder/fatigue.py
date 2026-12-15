"""Local constant-amplitude blocks. No life prediction or fatigue certification."""

import numpy as np

from ..cad.revb.common import METRIC
from .fields import mises
from .interface import FACES

SPECTRUM = {"LIFT": 800_000, "REACH": 150_000, "TILT": 50_000}
AREAS = np.array([METRIC[f.diameter][-1] for f in FACES for _ in f.sites])
PROOF = 970.0
# FDE Waterloo merged AA7075-T6xx digital fit. Source reports 2Nf (reversals).
# Use two high-cycle points as an illustrative secant, not T651 allowables.
SUT = 566.0
DERATE = 0.65
ANCHOR_N = 1_450_000 / 2
ANCHOR_MPA = 225.1
EXPONENT = np.log(345.0 / ANCHOR_MPA) / np.log(ANCHOR_N / (33_000 / 2))
# Axial threaded bolts, reference range only (EN 1993-1-9:2005 table 8.1).
BOLT_RANGE = 50.0


def curve(cycles):
    return DERATE * ANCHOR_MPA * (cycles / ANCHOR_N) ** (-EXPONENT)


def goodman(a, b):
    """Apply the mean correction at each identical material point."""
    amplitude = mises((a - b) / 2)
    tensile = np.maximum(np.linalg.eigvalsh((a + b) / 2)[..., -1], 0)
    if np.any(tensile >= SUT):
        raise ValueError("Mean stress outside Goodman model")
    return amplitude / (1 - tensile / SUT), amplitude, tensile


def block(start, peak, end):
    # The return to HOME need not reproduce the preceding HOME stress because of slip.
    # Take the more severe of the outbound and inbound ranges once per cycle.
    out = goodman(start, peak)
    back = goodman(end, peak)
    return tuple(np.where(out[0] >= back[0], a, b) for a, b in zip(out, back, strict=True))


def damage(amplitude, cycles):
    return cycles / ANCHOR_N * (amplitude / (ANCHOR_MPA * DERATE)) ** (1 / EXPONENT)


def bolt_damage(stress_range, cycles):
    return cycles / 2e6 * (stress_range / BOLT_RANGE) ** 3


def analyze(recovery, cycles):
    worst = np.zeros(recovery.basis.dx.shape)
    miner = np.zeros_like(worst)
    bolts = np.zeros(len(AREAS))
    result = {}
    for name, n in SPECTRUM.items():
        history = cycles[name]
        tensors = [recovery.field(s)[1] for s in history]
        eq, alt, mean = block(*tensors)
        index = np.unravel_index(eq.argmax(), eq.shape)
        worst = np.maximum(worst, eq)
        miner += damage(eq, n)
        stress_range = np.ptp([-s.forces[-len(AREAS) :] for s in history], axis=0) / AREAS
        bolts += bolt_damage(stress_range, n)
        result[name] = {
            "cycles": n,
            "goodman_MPa": eq[index],
            "amplitude_MPa": alt[index],
            "mean_tensile_MPa": mean[index],
            "at_mm": recovery.gauss[index].tolist(),
            "bolt_ranges_MPa": stress_range.tolist(),
        }
    critical = np.unravel_index(miner.argmax(), miner.shape)
    result.update(
        {
            "D_index": miner[critical],
            "D_at_mm": recovery.gauss[critical].tolist(),
            "bolt_D": bolts.tolist(),
            "goodman_MPa": worst.max(),
            "reference_MPa": curve(sum(SPECTRUM.values())),
            "utilization": worst.max() / curve(sum(SPECTRUM.values())),
            "below_anchor": bool(worst.max() < curve(ANCHOR_N)),
        }
    )
    return result, worst, miner

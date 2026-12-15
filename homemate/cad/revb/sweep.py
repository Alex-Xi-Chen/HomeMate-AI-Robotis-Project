"""Sample the transition between drawings. This is not a motion command."""

from itertools import combinations

import numpy as np

from ..assembly import HOME, LIFT
from ..export import check_interference
from .grip import hand
from .loads import CASE, level
from .model import robot


def transition(steps=11):
    # Endpoints are fully checked by export(). Only relative motion between
    # rigid subsets needs to be rechecked at intermediate samples.
    for case in ("REACH", "TILT"):
        check_interference(robot(CASE[case], 84, True))
        print(f"{case} clear", flush=True)
    for t in np.linspace(0.0, 1.0, steps)[1:-1]:
        q = [a + (b - a) * t for a, b in zip(HOME, LIFT, strict=True)]
        parts = robot(q, 126 - 42 * t)
        bodies = [p.placed for p in parts]
        boxes = [s.BoundingBox() for s in bodies]
        levels = [level(p) for p in parts]
        for i, j in combinations(range(len(parts)), 2):
            if levels[i] == levels[j]:
                continue
            a, b = boxes[i], boxes[j]
            if any(
                min(getattr(a, k + "max"), getattr(b, k + "max"))
                - max(getattr(a, k + "min"), getattr(b, k + "min"))
                < 1e-5
                for k in "xyz"
            ):
                continue
            vol = bodies[i].intersect(bodies[j]).Volume()
            if abs(vol) > 1e-4:
                raise ValueError(f"t={t}, {parts[i].code}/{parts[j].code}: {vol:.5f} mm3")
        print(f"t={t:.2f} clear", flush=True)
    for gap in (52, 84, 105, 126, 132):
        check_interference(hand(gap))
        print(f"gap {gap} clear", flush=True)

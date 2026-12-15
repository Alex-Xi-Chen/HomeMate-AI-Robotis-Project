"""Deterministic inference for the exported PPO actor. No Torch or pickle at runtime."""

from __future__ import annotations

import math
from itertools import pairwise
from pathlib import Path

import numpy as np

from ..control.drive import MAX_ANGULAR, MAX_LINEAR, Feedback, Velocity, tile_xy
from ..planning.navigator import Coord

CHECKPOINT = Path(__file__).with_name("waypoint.npz")
# The actor chooses both speed and turn direction every 50 ms.
ACTIONS = (
    Velocity(MAX_LINEAR, 0),
    Velocity(0, MAX_ANGULAR),
    Velocity(0, -MAX_ANGULAR),
    Velocity(0.27, 0.45),
    Velocity(0.27, -0.45),
)


def goal_error(state: Feedback, target: Coord) -> tuple[float, float]:
    x, y = tile_xy(target)
    bearing = math.atan2(y - state.y, x - state.x)
    return state.distance(target), math.remainder(bearing - state.yaw, math.tau)


def features(distance: float, bearing: float) -> np.ndarray:
    # Resolve small heading errors as well as large turns. No world coordinates.
    return np.array(
        [min(1.0, distance / 0.6), bearing / math.pi, math.tanh(20 * bearing)], dtype=np.float32
    )


class WaypointPolicy:
    """Two tanh layers followed by categorical action logits."""

    def __init__(self, path: Path = CHECKPOINT):
        sizes = (3, 32, 32, len(ACTIONS))
        self.layers = []
        with np.load(path, allow_pickle=False) as weights:
            if weights["version"].item() != 1:
                raise ValueError("Unsupported HomeMate actor version")
            for i, (n, m) in enumerate(pairwise(sizes)):
                w, b = weights[f"w{i}"], weights[f"b{i}"]
                if (
                    w.shape != (m, n)
                    or b.shape != (m,)
                    or not np.isfinite(w).all()
                    or not np.isfinite(b).all()
                ):
                    raise ValueError("Invalid actor parameters")
                self.layers.append((w, b))

    def action(self, observation: np.ndarray) -> int:
        x = observation
        for w, b in self.layers[:-1]:
            x = np.tanh(w @ x + b)
        w, b = self.layers[-1]
        return int(np.argmax(w @ x + b))

    def __call__(self, state: Feedback, target: Coord) -> Velocity:
        return ACTIONS[self.action(features(*goal_error(state, target)))]

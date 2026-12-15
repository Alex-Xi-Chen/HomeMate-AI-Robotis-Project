"""Nonlinear interface equilibrium with axial preload and incremental Coulomb slip."""

from dataclasses import dataclass

import numpy as np
from scipy.linalg import solve


@dataclass
class State:
    forces: np.ndarray
    motion: np.ndarray
    relative: np.ndarray
    plastic: np.ndarray
    load: np.ndarray
    residual: float
    iterations: int


def law(g, history, kn, kt, mu):
    """Normal compression only, tangential elastic predictor and radial return.

    Per-patch coordinates and forces are ordered (t1, t2, normal). A positive
    gap means separation. The last column of the sliding tangent couples normal
    pressure into shear and makes the Newton matrix nonsymmetric.
    """
    penetration = np.maximum(-g[:, 2], 0)
    normal = kn * penetration
    trial = g[:, :2] - history
    length = np.linalg.norm(trial, axis=1)
    direction = trial / np.maximum(length, 1e-30)[:, None]
    limit = mu * normal
    sliding = kt * length > limit
    force = np.column_stack((-direction * np.minimum(kt * length, limit)[:, None], normal))
    active = g[:, 2] <= 0
    tangent = np.zeros((len(g), 3, 3))
    tangent[:, 2, 2] = -kn * active
    tangent[:, 0, 0] = tangent[:, 1, 1] = -kt * active
    ids = sliding & active
    v = direction[ids]
    tangent[ids, :2, :2] = -(limit[ids] / length[ids])[:, None, None] * (
        np.eye(2) - v[:, :, None] * v[:, None, :]
    )
    tangent[ids, :2, 2] = (mu * kn[ids])[:, None] * v
    updated = g[:, :2] + force[:, :2] / kt[:, None]
    return force, tangent, updated


class Joint:
    def __init__(self, data, torque_factor=0.2, mu=0.14, normal=20000.0, shear=6000.0):
        self.data = data
        self.mu = mu
        self.kn = data["area"] * normal
        self.kt = data["area"] * shear
        if (
            min(torque_factor, mu, normal, shear) <= 0
            or not np.isfinite([torque_factor, mu, normal, shear]).all()
        ):
            raise ValueError("All assembly parameters must be finite and positive")
        if "preload_N" in data:
            # Standalone reduced system with no CAD / meshing dependencies.
            preload, self.kb = data["preload_N"], data["stiffness_N_mm"]
        else:
            from .interface import FACES

            preload = np.array([f.preload for f in FACES for _ in f.sites])
            self.kb = np.array([f.stiffness for f in FACES for _ in f.sites])
        self.preload = preload * 0.20 / torque_factor
        self.n = 3 * len(self.kn)
        self.ndof = self.n + len(self.preload)
        self.modes = data["modes"]
        self.map = np.column_stack((data["compliance"], self.modes))
        self.seat = None

    def evaluate(self, x, external, offset, history, install, predict=None):
        relative = self.map @ x + offset
        forces, tangent, plastic = law(
            relative[: self.n].reshape(-1, 3), history, self.kn, self.kt, self.mu
        )
        tension = (
            self.preload if install else self.preload + self.kb * (relative[self.n :] - self.seat)
        )
        residual = np.r_[
            x[: self.n] - forces.ravel(),
            x[self.n : self.ndof] + np.maximum(tension, 0),
            self.modes.T @ x[: self.ndof] + external,
        ]
        if predict is not None:
            # Linearize the weight increment at the equilibrated old gaps.
            # Applying self-weight to the temporarily pinned free body alone
            # would incorrectly open the joint before the reactions respond.
            move = self.data["influence"] * predict
            residual[: self.n] -= (tangent @ move[: self.n].reshape(-1, 3, 1)).ravel()
            residual[self.n : self.ndof] += self.kb * (tension > 0) * move[self.n :]
        jac = np.eye(len(x))
        jac[: self.n] -= (tangent @ self.map[: self.n].reshape(-1, 3, len(x))).reshape(self.n, -1)
        if not install:
            jac[self.n : self.ndof] += (self.kb * (tension > 0))[:, None] * self.map[self.n :]
        jac[self.ndof :, : self.ndof] = self.modes.T
        jac[self.ndof :, self.ndof :] = 0
        return residual, jac, relative, plastic

    def step(self, prior, load):
        install = prior is None
        history = np.zeros((len(self.kn), 2)) if install else prior.plastic
        x = np.zeros(self.ndof + 12) if install else np.r_[prior.forces, prior.motion]
        offset = self.data["influence"] * load[0]
        external = np.r_[self.data["gravity"] * load[0], load[1:]]

        def equations(y):
            return self.evaluate(y, external, offset, history, install)

        if not install:
            r, a, _, _ = self.evaluate(
                x,
                external,
                self.data["influence"] * prior.load[0],
                history,
                False,
                load[0] - prior.load[0],
            )
            x -= solve(a, r, assume_a="gen", check_finite=False)
        for iteration in range(45):
            residual, jac, relative, plastic = equations(x)
            norm = np.linalg.norm(residual)
            if norm < 1e-6:
                if install:
                    self.seat = relative[self.n :].copy()
                return State(
                    x[: self.ndof],
                    x[self.ndof :],
                    relative,
                    plastic,
                    load,
                    float(norm),
                    iteration,
                )
            change = solve(jac, -residual, assume_a="gen", check_finite=False)
            factor = 1.0
            while factor > 1 / 128 and np.linalg.norm(equations(x + factor * change)[0]) >= norm:
                factor /= 2
            x += factor * change
        raise RuntimeError(f"Contact iteration failed, residual {norm:.4g} N")

    def install(self):
        # Calibrate each fastener at zero operating load. From here its reference
        # length stays locked and the tensile force follows the axial spring law.
        return self.step(None, np.zeros(7))

    def ramp(self, prior, target, steps=8):
        states = []
        for load in np.linspace(prior.load, target, steps + 1)[1:]:
            prior = self.step(prior, load)
            states.append(prior)
        return states

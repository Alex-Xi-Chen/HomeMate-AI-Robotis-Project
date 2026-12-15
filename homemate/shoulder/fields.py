"""Recover the full quadratic displacement and stress fields from interface forces."""

import numpy as np
from skfem.models.elasticity import lame_parameters

from ..cad.revb.common import AL
from ..fea.cases import MATERIALS
from ..fea.solver import percentile
from .condense import read_mesh, weight
from .interface import LENGTH, operators


def mises(tensor):
    """von Mises invariant. Tensor axes come last."""
    deviator = tensor - np.trace(tensor, axis1=-2, axis2=-1)[..., None, None] * np.eye(3) / 3
    return np.sqrt(1.5 * np.sum(deviator**2, axis=(-2, -1)))


def stress(basis, u):
    lam, mu = lame_parameters(*MATERIALS[AL])
    grad = np.stack([basis.interpolate(axis).grad for axis in u.T], axis=0)
    strain = (grad + grad.swapaxes(0, 1)) / 2
    sigma = 2 * mu * strain + lam * np.eye(3)[:, :, None, None] * np.trace(strain)
    energy = 0.5 * np.sum(basis.dx * np.sum(strain * sigma, axis=(0, 1)))
    return sigma.transpose(2, 3, 0, 1), energy


class Recovery:
    def __init__(self, data, directory):
        self.data = data
        self.basis = read_mesh(data)
        self.xyz = self.basis.doflocs.T
        self.gauss = self.basis.global_coordinates().transpose(1, 2, 0)
        self.responses = np.load(directory / "recovery.npy", mmap_mode="r")
        self.rows, self.modes, self.free, _ = operators(self.basis, int(data["refine"]))
        if not np.allclose(self.modes, data["modes"], atol=1e-11):
            raise ValueError("Interface ordering differs from cache")
        self.body = weight(self.basis)

    def field(self, state):
        q = state.motion
        u = np.r_[state.forces, state.load[0]] @ self.responses + self.free @ q[:6]
        gap = self.rows @ u + self.modes[:, 6:] @ q[6:]
        rhs = self.rows.T @ state.forces + self.body * state.load[0]
        force = rhs.reshape(-1, 3)
        error_f = np.linalg.norm(force.sum(axis=0))
        error_m = np.linalg.norm(np.cross(self.xyz, force).sum(axis=0))
        error_gap = np.abs(gap - state.relative).max()
        u = u.reshape(-1, 3)
        sigma, energy = stress(self.basis, u)
        error_work = abs(np.sum(u * force) / (2 * energy) - 1)
        if (
            error_f > 1e-4
            or error_m > 0.01
            or error_gap > 1e-7
            or error_work > 1e-6
            or not np.isfinite(sigma).all()
        ):
            raise ValueError(f"Recovery failed: {error_f=} {error_m=} {error_gap=} {error_work=}")
        audit = {
            "balance_N": error_f,
            "balance_Nmm": error_m,
            "gap_error_mm": error_gap,
            "strain_energy_Nmm": energy,
            "work_relative_error": error_work,
        }
        return u, sigma, audit

    def metrics(self, state, pre, u, sigma, u0, sigma0):
        dx = self.basis.dx.sum(axis=1)
        diff = sigma - sigma0
        m = mises(sigma)
        inc = mises(diff)
        du = np.linalg.norm(u - u0, axis=1)
        return {
            "axis_mm": np.linalg.norm(state.motion[6:9] - pre.motion[6:9]),
            "axis_xyz_mm": (state.motion[6:9] - pre.motion[6:9]).tolist(),
            "rotation_mrad": 1000 * np.linalg.norm(state.motion[9:] - pre.motion[9:]) / LENGTH,
            "max_mm": du.max(),
            "max_at_mm": self.xyz[du.argmax()].tolist(),
            "absolute_mm": np.linalg.norm(u, axis=1).max(),
            "total_p99_MPa": percentile(mises(sigma.mean(axis=1)), dx),
            "total_peak_MPa": m.max(),
            "total_peak_at_mm": self.gauss.reshape(-1, 3)[m.argmax()].tolist(),
            "increment_p99_MPa": percentile(mises(diff.mean(axis=1)), dx),
            "increment_peak_MPa": inc.max(),
            "increment_peak_at_mm": self.gauss.reshape(-1, 3)[inc.argmax()].tolist(),
        }

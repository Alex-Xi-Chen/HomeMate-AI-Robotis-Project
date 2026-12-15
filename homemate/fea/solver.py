"""Small-strain isotropic elasticity on straight-sided quadratic tetrahedra."""

from dataclasses import dataclass

import numpy as np
from cvxopt import cholmod, matrix, spmatrix
from scipy.sparse import tril
from skfem import Basis, ElementTetP2, ElementVector, asm
from skfem.models.elasticity import lame_parameters, linear_elasticity

from .cases import Load
from .mesh import Model


def surface_weights(basis, facets):
    """Integrate N_i * [1,x,y,z] exactly on each six-node triangular face."""
    grid = basis.mesh
    corners = grid.facets[:, facets].T
    mids = basis.edge_dofs[0, grid.f2e[:, facets]].T
    xyz = grid.p.T[corners]
    area = 0.5 * np.linalg.norm(np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0]), axis=1)
    # Rows correspond to vertices 0,1,2 followed by edges 01,12,02.
    # Entry ij = integral of quadratic shape i times barycentric coordinate j.
    weights = np.array([[2, -1, -1], [-1, 2, -1], [-1, -1, 2], [8, 8, 4], [4, 8, 8], [8, 4, 8]]) / 60
    linear = np.concatenate((np.ones((*xyz.shape[:2], 1)), xyz), axis=2)
    result = np.zeros((basis.N, 4))
    np.add.at(result, np.column_stack((corners, mids)), area[:, None, None] * (weights @ linear))
    return result


def distribute(basis, facets, force, moment):
    """Apply F and moment about the local origin without any point constraints."""
    weights = surface_weights(basis, facets)
    area = weights[:, 0].sum()
    center = weights[:, 1:].sum(axis=0) / area
    offset = weights[:, 1:] - weights[:, :1] * center
    second = (basis.doflocs.T - center).T @ offset
    polar = np.eye(3) * np.trace(second) - second
    alpha = np.linalg.solve(polar, moment - np.cross(center, force))
    return weights[:, :1] * (force / area) + np.cross(alpha, offset)


def nodal_forces(model: Model, load: Load):
    """Integrate uniform body force and affine interface traction consistently."""
    basis = model.basis
    moment = np.cross(load.point, load.force)
    surface = distribute(basis, model.surface, load.force, moment)
    if not (
        np.allclose(surface.sum(axis=0), load.force, atol=1e-7, rtol=1e-9)
        and np.allclose(np.cross(basis.doflocs.T, surface).sum(axis=0), moment, atol=1e-6, rtol=1e-9)
    ):
        raise ValueError("Surface load did not preserve the prescribed wrench")
    # P2 tetra integral: -V/20 at each vertex, V/5 at each edge midpoint.
    volume = basis.dx.sum(axis=1)
    shares = volume[:, None] * np.array([-0.05] * 4 + [0.2] * 6)
    body = np.bincount(basis.element_dofs.T.ravel(), shares.ravel(), minlength=basis.N)
    return surface + (body / volume.sum())[:, None] * load.body


def stiffness(basis, material):
    vector = Basis(basis.mesh, ElementVector(ElementTetP2()), intorder=2)
    return asm(linear_elasticity(*lame_parameters(*material)), vector)


def solve_free(k, fixed_nodes, rhs):
    """One Cholesky factorization shared by all load cases for one mesh."""
    free = np.ones(k.shape[0], dtype=bool)
    free.reshape(-1, 3)[fixed_nodes] = False
    block = tril(k[free][:, free], format="coo")
    a = spmatrix(block.data, block.row, block.col, size=block.shape)
    b = matrix(rhs[free])
    cholmod.linsolve(a, b)
    solution = np.zeros_like(rhs)
    solution[free] = np.asarray(b)
    return solution


def stress(basis, u, material):
    """von Mises stress at the centroid and four Gauss points per tetrahedron."""
    lam, mu = lame_parameters(*material)
    grad = np.stack([basis.interpolate(axis).grad for axis in u.T], axis=0)
    sigma = mu * (grad + grad.swapaxes(0, 1))
    idx = np.arange(3)
    sigma[idx, idx] += lam * np.trace(grad)

    def von_mises(tensor):
        deviator = tensor.copy()
        deviator[idx, idx] -= np.trace(tensor) / 3
        return np.sqrt(1.5 * np.sum(deviator**2, axis=(0, 1)))

    # Tensor components are linear. Average the tensor before computing the invariant.
    return von_mises(sigma.mean(axis=-1)), von_mises(sigma).max(axis=-1)


def percentile(values, volume, fraction=0.99):
    order = np.argsort(values)
    cum = np.cumsum(volume[order])
    return float(values[order[np.searchsorted(cum, fraction * cum[-1])]])


@dataclass
class Field:
    load: Load
    forces: np.ndarray
    displacement: np.ndarray
    reaction: np.ndarray
    mises: np.ndarray
    peak: np.ndarray
    metrics: dict


def solve(model, material, loads):
    basis = model.basis
    xyz = basis.doflocs.T
    rhs = np.column_stack([nodal_forces(model, load).ravel() for load in loads])
    k = stiffness(basis, material)
    u = solve_free(k, model.fixed, rhs)
    residual = k @ u - rhs
    results = []
    for i, load in enumerate(loads):
        force = rhs[:, i].reshape(-1, 3)
        disp = u[:, i].reshape(-1, 3)
        imbalance = residual[:, i].reshape(-1, 3)
        reaction = np.zeros_like(imbalance)
        reaction[model.fixed] = imbalance[model.fixed]
        applied = force.sum(axis=0)
        torque = np.cross(xyz, force).sum(axis=0)
        error_f = np.linalg.norm(applied + reaction.sum(axis=0))
        error_m = np.linalg.norm(torque + np.cross(xyz, reaction).sum(axis=0))
        error_r = np.linalg.norm(imbalance - reaction) / np.linalg.norm(force)
        if error_f > 1e-4 or error_m > 0.01 or error_r > 1e-5 or not np.isfinite(disp).all():
            raise ValueError(f"Equilibrium failed: {error_f} N, {error_m} N mm, residual {error_r}")
        mises, peak = stress(basis, disp, material)
        motion = np.linalg.norm(disp, axis=1)
        metrics = {
            "case": load.name,
            "downstream_kg": load.carried_kg,
            "body_N": load.body.tolist(),
            "external_N": load.force.tolist(),
            "point_mm": load.point.tolist(),
            "force_N": applied.tolist(),
            "moment_Nmm": torque.tolist(),
            "reaction_N": reaction.sum(axis=0).tolist(),
            "reaction_Nmm": np.cross(xyz, reaction).sum(axis=0).tolist(),
            "balance_N": float(error_f),
            "balance_Nmm": float(error_m),
            "residual": float(error_r),
            "energy_Nmm": float(0.5 * np.sum(disp * force)),
            "max_mm": float(motion.max()),
            "max_at_mm": xyz[motion.argmax()].tolist(),
            "vm_p99_MPa": percentile(mises, basis.dx.sum(axis=1)),
            "vm_peak_MPa": float(peak.max()),
            "peak_cell_center_mm": xyz[basis.mesh.t[:, peak.argmax()]].mean(axis=0).tolist(),
        }
        results.append(Field(load, force, disp, reaction, mises, peak, metrics))
    return results

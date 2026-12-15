"""Static condensation of the free elastic bracket onto both bolted interfaces.

The six pins used during factorization are a coordinate gauge. The physical rigid
motion is left unknown and the Newton system enforces all six equilibrium equations.
"""

import time

import numpy as np
from cvxopt import cholmod, matrix, spmatrix
from scipy.linalg import qr
from scipy.sparse import tril
from skfem import Basis, ElementTetP2, MeshTet

from ..fea.cases import MATERIALS
from ..fea.mesh import build
from ..fea.solver import stiffness
from .interface import LENGTH, operators


def weight(basis):
    """Consistent nodal forces for one newton of downward self-weight."""
    volume = basis.dx.sum(axis=1)
    shares = volume[:, None] * np.array([-0.05] * 4 + [0.20] * 6)
    vec = np.zeros((basis.N, 3))
    vec[:, 2] = -np.bincount(basis.element_dofs.T.ravel(), shares.ravel()) / volume.sum()
    return vec.ravel()


def reduce_model(component, level, directory, refine=1):
    directory.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    part = component.part
    model = build(part, level)
    basis = model.basis
    rows, modes, free, properties = operators(basis, refine)
    body = weight(basis)
    print(
        "mesh",
        level,
        basis.nelems,
        basis.N,
        rows.shape,
        "bearing areas",
        properties["bearing"],
        flush=True,
    )
    pins = qr(free.T, pivoting=True, mode="economic")[2][:6]
    if np.linalg.matrix_rank(free[pins]) != 6:
        raise ValueError("Rigid modes not independent")
    kept = np.ones(len(free), bool)
    kept[pins] = False
    k = stiffness(basis, MATERIALS[part.material])
    lower = tril(k[kept][:, kept], format="coo")
    a = spmatrix(lower.data, lower.row, lower.col, size=lower.shape)
    del lower, k
    factor = cholmod.symbolic(a)
    cholmod.numeric(a, factor)
    del a
    print("factorized", time.perf_counter() - start, flush=True)
    # Write the recovery basis by blocks, keeping RAM use independent of cache size.
    recovery = np.lib.format.open_memmap(
        directory / "recovery.npy",
        mode="w+",
        dtype="float64",
        shape=(1 + rows.shape[0], len(free)),
    )
    for i in range(0, rows.shape[0], 32):
        block = rows[i : i + 32].toarray()
        b = matrix(block[:, kept].T)
        cholmod.solve(factor, b)
        recovery[i : i + len(block), kept] = np.asarray(b).T
    b = matrix(body[kept])
    cholmod.solve(factor, b)
    recovery[-1, kept] = np.asarray(b).ravel()
    recovery.flush()
    influence = rows @ recovery.T
    flex = influence[:, :-1]
    if not np.allclose(flex, flex.T, rtol=1e-7, atol=1e-12):
        raise ValueError("Lost reciprocal symmetry")
    loads = {}
    for load in component.loads:
        force = load.force
        loads[load.name] = np.r_[-load.body[2], force, np.cross(load.point, force) / LENGTH]
    np.savez(
        directory / "model.npz",
        p=basis.mesh.p,
        t=basis.mesh.t,
        pins=pins,
        mass_g=1000 * part.mass,
        quality=model.quality,
        volume_error=model.volume_error,
        modes=modes,
        compliance=flex,
        influence=influence[:, -1],
        gravity=free.T @ body,
        refine=refine,
        **properties,
        **loads,
    )
    print("condensed", time.perf_counter() - start, flush=True)


def read_mesh(data):
    return Basis(MeshTet(data["p"], data["t"]), ElementTetP2(), intorder=2)

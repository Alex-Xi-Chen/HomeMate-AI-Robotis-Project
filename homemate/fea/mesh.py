"""Tetrahedralize exact Rev B STEP solids, then identify complete bore walls."""

from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import gmsh
import numpy as np
from skfem import Basis, ElementTetP2, MeshTet

from .cases import LEVELS, SIZES, interfaces


def tetrahedra(solid, size, curvature):
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "component.step"
        solid.exportStep(str(path))
        gmsh.initialize([], readConfigFiles=False)
        try:
            for key, value in {
                "General.Terminal": 0,
                "General.NumThreads": 1,
                "Mesh.MeshSizeMax": size,
                "Mesh.MeshSizeMin": 0.12 * size,
                "Mesh.MeshSizeFromPoints": 0,
                "Mesh.MeshSizeExtendFromBoundary": 0,
                "Mesh.MeshSizeFromCurvature": curvature,
                "Mesh.Algorithm3D": 1,
                "Mesh.Optimize": 1,
                "Mesh.RandomSeed": 42,
            }.items():
                gmsh.option.setNumber(key, value)
            gmsh.model.occ.importShapes(str(path))
            gmsh.model.occ.synchronize()
            if len(gmsh.model.getEntities(3)) != 1:
                raise ValueError("A component must be one connected solid")
            mesh = gmsh.model.mesh
            mesh.generate(3)
            tags, points, _ = mesh.getNodes()
            ids, conn = mesh.getElementsByType(4)
            if not len(ids) or len(mesh.getElementTypes(3)) != 1:
                raise ValueError("Expected only four-corner tetrahedral geometry")
            quality = mesh.getElementQualities(ids, "minSICN")
            if not np.all(quality > 0):
                raise ValueError("Inverted or degenerate tetrahedron")
            used, indices = np.unique(conn, return_inverse=True)
            order = np.argsort(tags)
            nodes = order[np.searchsorted(tags[order], used)]
            grid = MeshTet(points.reshape(-1, 3)[nodes].T.copy(), indices.reshape(-1, 4).T.copy())
            return grid.oriented(), float(quality.min())
        finally:
            gmsh.finalize()


@dataclass
class Model:
    basis: Basis
    fixed: np.ndarray
    surface: np.ndarray
    quality: float
    volume_error: float
    size: float


def build(part, level):
    scale, curvature = LEVELS[level]
    size = SIZES[part.code] * scale
    grid, quality = tetrahedra(part.solid, size, curvature)
    basis = Basis(grid, ElementTetP2(), intorder=2)
    error = basis.dx.sum() / part.solid.Volume() - 1
    if abs(error) > 0.03:
        raise ValueError(f"Mesh volume error {error:.2%}")
    exterior = grid.boundary_facets()
    triangles = grid.p.T[grid.facets[:, exterior].T]
    fixed, loaded = (exterior[region.triangles(triangles)] for region in interfaces(part.code))
    fixed_nodes = basis.get_dofs(facets=fixed).all()
    if (
        not len(loaded)
        or not len(fixed_nodes)
        or np.intersect1d(fixed_nodes, basis.get_dofs(facets=loaded).all()).size
    ):
        raise ValueError("Invalid interface selection")
    return Model(basis, fixed_nodes, loaded, quality, float(error), size)

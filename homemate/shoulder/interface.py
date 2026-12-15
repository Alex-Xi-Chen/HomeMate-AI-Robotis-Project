"""Surface-integrated interface coordinates for both L01 flanges, in N and mm."""

from dataclasses import dataclass
from math import pi

import numpy as np
from scipy.sparse import coo_matrix, kron, vstack
from scipy.spatial import cKDTree

from ..cad.revb.arm import B17, F14
from ..cad.revb.common import METRIC, pcd
from ..cad.revb.loads import TORQUE

# Axes in the rows: two tangents, then the normal pointing into the shoulder.
DIRECTIONS = (np.eye(3), np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]))
LENGTH = 40.0  # condition the six rigid coordinates, rotations multiplied by 40 mm
STEEL_E = 210000.0


@dataclass(frozen=True)
class Face:
    group: str
    sites: list
    diameter: int
    grip: float
    head: float
    plane: float
    inner: float
    outer: float
    bands: int
    sectors: int

    @property
    def preload(self):
        return TORQUE[self.group] * 1000 / (0.20 * self.diameter)

    @property
    def stiffness(self):
        return STEEL_E * METRIC[self.diameter][-1] / (self.grip + self.diameter)


# Plane and head ordinates are signed along the inward normal. The moving J2
# housing has a second, unused, through pattern offset 10 degrees.
FACES = (
    Face("J1O", F14.out, 5, 10, -82, -92, F14.bore / 2 + 1, F14.face / 2, 3, 24),
    Face("J2S", B17.fix, 3, 5, 9, 4, 30, B17.dia / 2, 2, 36),
)


def rigid(xyz):
    """u = translation + rotation cross x. Coordinates about the local origin."""
    result = np.zeros((len(xyz), 3, 6))
    result[:, :, :3] = np.eye(3)
    result[:, :, 3:] = np.cross(np.eye(3), xyz[:, None, :] / LENGTH).transpose(0, 2, 1)
    return result.reshape(-1, 6)


def sampling(order):
    # Centroids of order² equal sub-triangles. These define quadrature patches,
    # not new tetrahedra. Use the full P2 interpolation for all load maps.
    points = []
    for i in range(order):
        for j in range(order - i):
            points.append((i + 1 / 3, j + 1 / 3))
            if i + j < order - 1:
                points.append((i + 2 / 3, j + 2 / 3))
    a, b = np.array(points).T / order
    c = 1 - a - b
    return np.column_stack((a, b, c)), np.column_stack(
        (
            a * (2 * a - 1),
            b * (2 * b - 1),
            c * (2 * c - 1),
            4 * a * b,
            4 * b * c,
            4 * a * c,
        )
    )


def patches(basis, index, heads, refine=1):
    """One row per polar cell or head footprint. Preserve translation and moment."""
    face = FACES[index]
    axes = DIRECTIONS[index]
    grid = basis.mesh
    facets = grid.boundary_facets()
    xyz = grid.p.T @ axes.T
    plane = face.head if heads else face.plane
    keep = np.abs(xyz[grid.facets[:, facets], 2] - plane) < 1e-6
    facets = facets[keep.all(axis=0)]
    vertices = grid.facets[:, facets].T
    nodes = np.column_stack((vertices, basis.edge_dofs[0, grid.f2e[:, facets]].T))
    xy = xyz[vertices, :2]
    area = np.abs(np.linalg.det(xy[:, 1:] - xy[:, :1])) / 2
    bary, shape = sampling(8)
    points = (bary @ xy).reshape(-1, 2)
    if heads:
        distance, ids = cKDTree(face.sites).query(points)
        include = distance <= METRIC[face.diameter][0] / 2
        count = len(face.sites)
    else:
        r = np.linalg.norm(points, axis=1)
        include = (r >= face.inner) & (r <= face.outer)
        if index == 1:
            distance, _ = cKDTree(pcd(80, 12, 10)).query(points)
            include &= distance > 1.7
        sectors = face.sectors * refine
        bands = face.bands * refine
        band = (
            np.floor((r - face.inner) * bands / (face.outer - face.inner))
            .astype(int)
            .clip(0, bands - 1)
        )
        # The refined grid bisects each original sector, including the bolt holes.
        angle = np.arctan2(points[:, 1], points[:, 0]) / (2 * pi)
        ids = band * sectors + (
            np.floor(angle * sectors + 0.5 * (refine % 2)).astype(int) % sectors
        )
        count = bands * sectors
    samples = np.flatnonzero(include)
    triangles, places = np.divmod(samples, len(shape))
    weights = area[triangles] / len(shape)
    a = np.bincount(ids[include], weights, minlength=count)
    if np.any(a <= 0):
        raise ValueError(f"Empty contact cell on {face.group}")
    values = shape[places] * (weights / a[ids[include]])[:, None]
    projector = coo_matrix(
        (values.ravel(), (np.repeat(ids[include], 6), nodes[triangles].ravel())),
        shape=(count, basis.N),
    ).tocsr()
    if not np.allclose(projector.sum(axis=1), 1):
        raise ValueError("Rigid translation is not preserved")
    return projector, a


def operators(basis, refine=1):
    traction = []
    bolt = []
    areas = []
    centers = []
    head_areas = []
    sides = []
    for i, axes in enumerate(DIRECTIONS):
        pads, area = patches(basis, i, False, refine)
        heads, bearing = patches(basis, i, True)
        areas.extend(area)
        centers.extend(pads @ basis.doflocs.T)
        head_areas.extend(bearing)
        sides.extend([i] * len(area))
        traction.append(kron(pads, axes, format="csr"))
        bolt.append(kron(heads, axes[2:3], format="csr"))
    rows = vstack(traction + bolt, format="csr")
    moves = np.repeat(sides, 3).tolist() + [i for i, face in enumerate(FACES) for _ in face.sites]
    free = rigid(basis.doflocs.T)
    g = rows @ free
    modes = np.column_stack((g, -g * np.array(moves)[:, None]))
    return (
        rows,
        modes,
        free,
        {
            "area": np.array(areas),
            "centers": np.array(centers),
            "side": np.array(sides),
            "bearing": np.array(head_areas),
        },
    )

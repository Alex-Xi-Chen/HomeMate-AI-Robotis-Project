"""Repeat the L01 reach case with a bonded annular support on the same mesh."""

import json
from dataclasses import replace
from math import pi

import numpy as np

from ..cad.revb.arm import F14
from .cases import MATERIALS
from .solver import solve, surface_weights


def bonded_shoulder(model, component, reference):
    basis = model.basis
    mesh = basis.mesh
    facets = mesh.boundary_facets()
    face = mesh.p.T[mesh.facets[:, facets].T]
    radii = np.linalg.norm(face.mean(axis=1)[:, :2], axis=1)
    on_plane = (np.abs(face[:, :, 2] + 92) < 1e-5).all(axis=1)
    inner, outer = F14.bore / 2 + 1, F14.face / 2
    annulus = facets[on_plane & (radii > inner) & (radii < outer)]
    area = surface_weights(basis, annulus)[:, 0].sum()
    nominal = pi * (outer**2 - inner**2 - len(F14.out) * 2.75**2)
    if abs(area / nominal - 1) > 0.05:
        raise ValueError("Shoulder contact area changed, check the datum and bolt pattern")
    variant = replace(model, fixed=basis.get_dofs(facets=annulus).all())
    reach = next(load for load in component.loads if load.name == "REACH")
    field = solve(variant, MATERIALS[component.part.material], [reach])[0]
    return {
        "code": "L01",
        "fixed_area_mm2": float(area),
        "nominal_area_mm2": nominal,
        "fixed_nodes": len(variant.fixed),
        "reference": reference,
        "bonded": field.metrics,
    }


def write_case(out, model, component, reference):
    report = bonded_shoulder(model, component, reference)
    (out / "shoulder-support.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )

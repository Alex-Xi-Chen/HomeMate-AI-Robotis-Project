"""Numerical checks on analytical solutions and Rev B load paths."""

from math import pi

import numpy as np
import pytest

for dependency in ("cadquery", "gmsh", "skfem", "cvxopt"):
    pytest.importorskip(dependency)

from skfem import Basis, ElementTetP2, MeshTet

from homemate.cad.revb.loads import CASE, G, drive_rows, level
from homemate.cad.revb.model import robot
from homemate.fea.cases import FACTOR, SIZES, Load, components, transform
from homemate.fea.mesh import Model, build
from homemate.fea.solver import (
    distribute,
    nodal_forces,
    percentile,
    solve,
    surface_weights,
)


@pytest.fixture(scope="module")
def bar():
    grid = MeshTet.init_tensor(
        np.linspace(0, 40, 7), np.linspace(-2, 2, 4), np.linspace(-3, 3, 4)
    ).oriented()
    basis = Basis(grid, ElementTetP2(), intorder=2)
    fixed = basis.get_dofs(lambda xyz: np.isclose(xyz[0], 0)).all()
    loaded = grid.facets_satisfying(lambda xyz: np.isclose(xyz[0], 40))
    return Model(basis, fixed, loaded, 1.0, 0, 0)


def test_consistent_force_couple_and_weight(bar):
    xyz = bar.basis.doflocs.T
    f, m = np.array([1.3, -20.0, -3.5]), np.array([-39.0, 113.0, -700.0])
    face = distribute(bar.basis, bar.surface, f, m)
    np.testing.assert_allclose(face.sum(axis=0), f, atol=1e-10)
    np.testing.assert_allclose(np.cross(xyz, face).sum(axis=0), m, atol=1e-10)
    load = Load("gravity", np.array([0.0, 0.0, -13.0]), f, np.array([45.0, 3.0, 11.0]), 1.0)
    nodal = nodal_forces(bar, load)
    np.testing.assert_allclose(nodal.sum(axis=0), load.body + f, atol=1e-10)
    np.testing.assert_allclose(
        np.cross(xyz, nodal).sum(axis=0), np.cross(load.point, f) + [0, 260, 0], atol=1e-10
    )


def test_exact_tension_and_pure_bending(bar):
    # With nu=0 a fully fixed root is compatible with both exact 3D fields.
    # Opposite eccentric axial loads give a pure moment after superposition.
    E = 70000
    loads = [
        Load(str(y), np.zeros(3), np.array([240.0, 0.0, 0.0]), np.array([40.0, y, 0.0]), 0.0)
        for y in (0, 2)
    ]
    tension, combined = solve(bar, (E, 0.0), loads)
    x, y, _ = bar.basis.doflocs
    np.testing.assert_allclose(tension.displacement[:, 0], 10 * x / E, atol=1e-11)
    np.testing.assert_allclose(tension.mises, 10, atol=1e-8)
    np.testing.assert_allclose(tension.peak, 10, atol=1e-8)
    inertia = 6 * 4**3 / 12
    curvature = 480 / (E * inertia)
    exact = curvature * np.column_stack([x * y, -0.5 * x**2, np.zeros_like(x)])
    np.testing.assert_allclose(combined.displacement - tension.displacement, exact, atol=1e-10)
    centers_y = y[bar.basis.mesh.t].mean(axis=0)
    np.testing.assert_allclose(combined.mises, abs(10 + curvature * E * centers_y), atol=1e-8)


def test_volume_quantile_respects_nonuniform_mesh():
    assert percentile(np.array([40, 1, 12]), np.array([1.0, 990.0, 9.0])) == 1


@pytest.fixture(scope="module")
def arm():
    return components(SIZES)


def test_reach_load_reproduces_shoulder_moment(arm):
    link = arm["L02"]
    reach = next(load for load in link.loads if load.name == "REACH")
    center = np.array(link.part.solid.Center().toTuple())
    moment = np.cross(center, reach.body) + np.cross(reach.point, reach.force)
    # The J2 output flange and output screws have zero net first moment about J2.
    angles = CASE["REACH"]
    drives, _ = drive_rows(robot(angles, 84, True), angles, "REACH")
    assert abs(moment[1]) / (FACTOR * 1000) == pytest.approx(drives[1]["Tg"], abs=1e-5)


def test_load_paths_do_not_double_count_joint_parts(arm):
    full = robot(CASE["LIFT"], 84, True)
    total = sum(p.mass for p in full if level(p))
    for code in SIZES:
        if code == "G11":
            continue
        part = arm[code]
        home, lift, *rest = part.loads
        assert lift.carried_kg - home.carried_kg == pytest.approx(0.40)
        assert all(load.carried_kg == pytest.approx(lift.carried_kg) for load in rest)
        if code == "B04":
            assert lift.carried_kg == pytest.approx(total)
        else:
            i = int(code[-1])
            for p in full:
                if p.group in (f"J{i}", f"J{i}S", f"J{i}O"):
                    total -= p.mass
            # group Ji contains link L0(i-1), except at the turntable.
            assert lift.carried_kg + part.part.mass == pytest.approx(total)
        assert np.linalg.norm(lift.force) == pytest.approx(FACTOR * G * lift.carried_kg)


def test_pad_and_bolt_regions(arm):
    finger = arm["G11"]
    model = build(finger.part, "coarse")
    area = surface_weights(model.basis, model.surface)[:, 0].sum()
    assert area == pytest.approx(28 * 48, rel=0.05)
    assert len(model.fixed) > 12
    assert finger.loads[-1].force[0] == pytest.approx(12.0)
    assert finger.loads[-1].force[2] < finger.loads[0].force[2]
    assert np.allclose(transform(finger.part.loc)[0][:, 2], [0, 0, 1], atol=1e-6)


def test_rev_b_bore_area(arm):
    model = build(arm["L02"].part, "coarse")
    area = surface_weights(model.basis, model.surface)[:, 0].sum()
    assert area == pytest.approx(12 * 2 * pi * 1.7 * 5, rel=0.03)

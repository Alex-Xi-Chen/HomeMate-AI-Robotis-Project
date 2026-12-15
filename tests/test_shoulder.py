"""Assembly, contact, fatigue and an uncondensed equilibrium test on the actual part."""

import numpy as np
import pytest

for dependency in ("cadquery", "gmsh", "skfem", "cvxopt"):
    pytest.importorskip(dependency)

from homemate.fea.cases import MATERIALS, components
from homemate.fea.solver import stiffness
from homemate.shoulder.assembly import tool_access
from homemate.shoulder.condense import reduce_model
from homemate.shoulder.contact import Joint, law
from homemate.shoulder.design import design
from homemate.shoulder.fatigue import SUT, block, bolt_damage, curve, damage, goodman
from homemate.shoulder.fields import Recovery
from homemate.shoulder.interface import FACES, sampling


def test_contact_open_stick_and_slip_derivatives():
    gaps = np.array([[0.5, 0.2, 0.1], [0.01, 0.01, -0.1], [0.4, -0.3, -0.1]])
    args = (np.zeros((3, 2)), np.full(3, 1000.0), np.full(3, 200.0), 0.15)
    forces, tangent, updated = law(gaps, *args)
    np.testing.assert_allclose(forces, [[0, 0, 0], [-2, -2, 100], [-12, 9, 100]])
    np.testing.assert_allclose(updated[0], gaps[0, :2])
    np.testing.assert_allclose(updated[1], 0, atol=1e-14)
    for i, delta in enumerate(np.eye(3) * 1e-7):
        fd = (law(gaps + delta, *args)[0] - law(gaps - delta, *args)[0]) / 2e-7
        np.testing.assert_allclose(fd, tangent[:, :, i], atol=1e-6)
    # Shear unloads elastically about the slip offset on reversal.
    rev = gaps.copy()
    rev[2, :2] = updated[2]
    np.testing.assert_allclose(law(rev, updated, *args[1:])[0][2], [0, 0, 100], atol=1e-12)


def test_face_quadrature_rigid_field():
    bary, shape = sampling(8)
    vertices = np.array([[-3.0, 4.0, 7.0], [1.0, -5.0, 2.0], [5.0, 2.0, 3.0]])
    points = np.vstack((vertices, (vertices + np.roll(vertices, -1, axis=0)) / 2))
    np.testing.assert_allclose(shape.sum(axis=1), 1)
    np.testing.assert_allclose(shape @ points, bary @ vertices, atol=1e-13)
    np.testing.assert_allclose((shape @ points).mean(axis=0), vertices.mean(axis=0))


def test_goodman_uses_tensor_range_and_local_mean():
    tension = np.diag([100.0, 0.0, 0.0])
    assert goodman(-tension, tension)[0] == pytest.approx(100)
    assert goodman(0 * tension, tension)[0] == pytest.approx(50 / (1 - 50 / SUT))
    assert goodman(-tension, 0 * tension)[0] == pytest.approx(50)
    assert block(0 * tension, tension, -tension)[0] == pytest.approx(100)
    # Opposite shear signs have equal Mises invariants, but a nonzero range.
    shear = np.array([[0.0, 10.0, 0.0], [10.0, 0.0, 0.0], [0.0, 0.0, 0.0]])
    assert goodman(-shear, shear)[0] == pytest.approx(np.sqrt(3) * 10)
    with pytest.raises(ValueError, match="Goodman"):
        goodman(tension * 6, tension * 7)


def test_cycle_count_and_stress_range_conventions():
    assert curve(725000) == pytest.approx(0.65 * 225.1)
    assert curve(16500) == pytest.approx(0.65 * 345.0)
    assert damage(curve(1e6), 1e6) == pytest.approx(1.0)
    assert bolt_damage(50.0, 2e6) == pytest.approx(1.0)
    assert bolt_damage(25.0, 2e6) == pytest.approx(1 / 8)


@pytest.fixture(scope="module")
def bracket():
    return components(["L01"])["L01"]


def test_variant_preserves_interfaces_and_updates_self_weight(bracket):
    selected = design(bracket, "S4R")
    assert bracket.part.mass < selected.part.mass < 1.05 * bracket.part.mass
    assert tool_access(selected.part.solid) == 24
    for b, s in zip(bracket.loads, selected.loads, strict=True):
        np.testing.assert_allclose(b.force, s.force)
        np.testing.assert_allclose(b.point, s.point)
        np.testing.assert_allclose(b.body / bracket.part.mass, s.body / selected.part.mass)
    assert FACES[0].preload == pytest.approx(4000.0)
    assert FACES[1].preload == pytest.approx(1250 / 0.6)


def test_recovered_nodal_equilibrium_without_pins(tmp_path, bracket):
    # Reassemble all rows (including the six temporary factorization pins).
    reduce_model(bracket, "coarse", tmp_path)
    with np.load(tmp_path / "model.npz") as arrays:
        data = dict(arrays)
    rec = Recovery(data, tmp_path)
    k = stiffness(rec.basis, MATERIALS[bracket.part.material])
    joint = Joint(data)
    pre = joint.install()
    np.testing.assert_allclose(-pre.forces[joint.n :], joint.preload, atol=1e-6)
    home = joint.ramp(pre, data["HOME"], steps=2)[-1]
    reach = joint.ramp(home, data["REACH"], steps=4)[-1]
    for st in (pre, home, reach):
        u, _, _ = rec.field(st)
        rhs = rec.rows.T @ st.forces + rec.body * st.load[0]
        np.testing.assert_allclose(k @ u.ravel(), rhs, atol=1e-5)
        np.testing.assert_allclose(rec.modes[:, 6:].T @ st.forces, -st.load[1:], atol=1e-6)
        tensions = joint.preload + joint.kb * (st.relative[joint.n :] - joint.seat)
        np.testing.assert_allclose(-st.forces[joint.n :], tensions.clip(min=0), atol=1e-6)
        contact = st.forces[: joint.n].reshape(-1, 3)
        assert contact[:, 2].min() >= -1e-6
        assert (np.linalg.norm(contact[:, :2], axis=1) <= joint.mu * contact[:, 2] + 1e-6).all()
    assert (contact[:, 2] < 1e-6).any()
    assert not np.allclose(reach.plastic, pre.plastic)

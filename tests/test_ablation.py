"""Matched routing, camera registration, controls and published physical outcomes."""

from __future__ import annotations

import copy
import io
import json
import zipfile
from types import SimpleNamespace

import numpy as np
import pytest

from homemate.ablation.archive import arrays, decode, digest, encode
from homemate.ablation.audit import outputs, training, validate, verify
from homemate.ablation.locked import MatchedPlanner
from homemate.ablation.locked import verify as verify_locked
from homemate.ablation.protocol import CONDITIONS, MODES, N_NEG, N_POS, REPORT, SEEDS
from homemate.ablation.scene import fixtures
from homemate.ablation.statistics import paired
from homemate.manipulation.model import NAMES


def test_camera_registration_respects_crop_and_optical_axes():
    torch = pytest.importorskip("torch")
    pytest.importorskip("open3d")
    from homemate.ablation.dataset import registered_view
    from homemate.ablation.model import project_groups
    from homemate.rgbd.cloud import FOCAL, to_world
    from homemate.rgbd.perception import crop, crop_bounds

    rng = np.random.default_rng(521)
    rgb = rng.integers(0, 256, size=(448, 448, 3), dtype=np.uint8)
    pose = SimpleNamespace(x=4.8, y=-2.4, yaw=-1.53)
    u, v = rng.uniform(100, 210, 256), rng.uniform(123, 243, 256)
    z = rng.uniform(0.3, 0.4, 256)
    xyz = to_world(
        np.column_stack(((u - 223.5) * z / FOCAL, (v - 223.5) * z / FOCAL, z)), pose
    ).astype("f4")
    item = SimpleNamespace(sample=lambda: xyz, bbox=(100, 123, 210, 243))
    pixels, pts, matrix = registered_view(rgb, item, 2, pose)
    np.testing.assert_array_equal(pixels, crop(rgb, item.bbox))
    left, top, size = crop_bounds(item.bbox)
    x = pts - pts.astype(float).mean(0)
    normalized = x / np.linalg.norm(x, axis=1).max()
    actual = project_groups(
        torch.from_numpy(normalized[None].astype("f4")), torch.from_numpy(matrix[None])
    )
    expected = np.column_stack((u + 0.5 - left, v + 0.5 - top)) * 7 / size
    np.testing.assert_allclose(actual[0].numpy(), expected, atol=3e-5)
    with pytest.raises(ValueError):
        project_groups(torch.zeros(1, 10, 3), torch.zeros(1, 3, 4))


def test_matched_heads_and_isolation_before_pooling():
    torch = pytest.importorskip("torch")
    from homemate.ablation.model import AlignedFusion, bias
    from homemate.cross.features import DIMS

    torch.manual_seed(37)
    x = [torch.randn(2, *d, requires_grad=True) for d in DIMS]
    x.append(
        torch.tensor(
            [[[1.0, 0.0, 0.0, 3.0], [0.0, 1.0, 0.0, 3.0], [0.0, 0.0, 0.0, 1.0]]]
        ).repeat(2, 1, 1)
    )
    net = AlignedFusion("self").eval()
    assert sum(p.numel() for p in net.parameters()) == 193572
    a = net(x)[1]
    assert a["image_query"].shape == (2, 4, 50, 50)
    assert a["cloud_query"].shape == (2, 4, 11, 11)
    y = [*x[:2], x[2] + 2, x[3], x[4]]
    torch.testing.assert_close(a["image_query"], net(y)[1]["image_query"])
    net.mode = "cross"
    logits, b = net(x)
    assert b["image_query"].shape == (2, 4, 50, 11)
    assert b["cloud_query"].shape == (2, 4, 11, 50)
    assert not torch.allclose(b["image_query"], net(y)[1]["image_query"])
    logits.sum().backward()
    assert all(t.grad.abs().sum() > 0 for t in x[:4])
    prior = bias(net.centers, net.centers)
    assert not prior[:, 0].any() and not prior[:, :, 0].any()
    assert prior[0, 1, 1] > prior[0, 1, 2] > prior[0, 1, 49]


def test_zero_discordance_and_exact_test():
    equal = paired([(True, True)] * 79 + [(False, False)])
    assert equal["delta_pp"] == 0 and equal["mcnemar_exact_p"] == 1
    assert equal["ci95_pp"][0] < 0 < equal["ci95_pp"][1]
    other = paired([(False, True)] * 6 + [(False, False)] * 4)
    assert other["delta_pp"] == 60 and other["mcnemar_exact_p"] == pytest.approx(2 / 64)
    with pytest.raises(ValueError):
        paired([])


def test_locked_planner_matches_exact_state_and_goal():
    def plan(angles, goal):
        def point(time):
            return SimpleNamespace(
                time_from_start=SimpleNamespace(sec=time, nanosec=0),
                positions=list(angles),
            )

        calls.append(True)
        return SimpleNamespace(joint_names=NAMES, points=[point(0), point(1)])

    calls = []
    planner = MatchedPlanner(
        SimpleNamespace(plan=plan, solve=None, state=None, update_scene=None)
    )
    q = [0.0] * 6
    target = SimpleNamespace(joint_positions=dict.fromkeys(NAMES, 0.0))
    a = planner.plan(q, target)
    a.points.clear()
    assert len(planner.plan(q, target).points) == 2
    target.joint_positions[NAMES[0]] = 1e-8
    planner.plan(q, target)
    q[-1] = 0.01
    planner.plan(q, target)
    assert (
        len(calls) == 3
        and len(planner.used) == 4
        and planner.used[0] == planner.used[1]
    )


def test_lossless_archive_and_sensor_hash():
    rgb = np.zeros((448, 448, 3), dtype=np.uint8)
    depth = np.random.default_rng(23).uniform(0.1, 0.8, (448, 448)).astype("<f4")
    sha = digest(rgb, depth, *arrays(rgb, depth))
    sample = {"rgb": rgb, "depth": depth, "sha": sha, "odom": np.zeros(3)}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("inputs/a.npz", encode(sample))
    with zipfile.ZipFile(out) as z:
        np.testing.assert_array_equal(decode(z, "a")[1], depth)
    sample["depth"][0, 0] += 0.01
    with pytest.raises(ValueError):
        encode(sample)


def test_fixtures_training_and_interventions():
    checkpoints = training()
    assert set(checkpoints) == set(MODES)
    assert all(set(d) == set(map(str, SEEDS)) for d in checkpoints.values())
    cases = fixtures()
    for c in CONDITIONS:
        names = [k for k, v in cases.items() if v.condition == c]
        assert len(names) == N_POS + N_NEG
        assert sum(name.startswith("mug-") for name in names) == N_POS
    assert len(cases["mug-combined-00"].worktop_boxes) == 3
    assert len(cases["mug-clutter-01"].worktop_boxes) == 2


def test_recompute_both_experiments_and_reject_corruption():
    for prefix, check in [("", verify), ("locked-", verify_locked)]:
        rows, report = check()
        assert len(rows) == 2 * len(fixtures())
        for name, text in outputs(rows, report).items():
            assert (REPORT / (prefix + name)).read_text() == text
    name = "mug-occlusion-00"
    with zipfile.ZipFile(REPORT / "paired.zip") as z:
        row = json.loads(z.read(f"cross/{name}.json"))
        sha = decode(z, name)[-1]
    keys = training()["cross"]
    for change in ("member", "hold", "mode"):
        bad = copy.deepcopy(row)
        if change == "member":
            bad["observation"]["instances"][0]["members"][str(SEEDS[0])]["can"] += 0.2
        elif change == "hold":
            bad["series"][-1][4] = 0.0
        else:
            bad["observation"]["mode"] = "self"
        with pytest.raises(ValueError):
            validate(bad, "cross", name, fixtures()[name], sha, keys)


def test_diagnostic_and_supplementary_records():
    from homemate.ablation.challenge import challenges
    from homemate.ablation.challenge_report import verify as verify_challenge
    from homemate.ablation.delivery import check
    from homemate.ablation.diagnostics import diagnose

    assert json.loads((REPORT / "delivery.json").read_text()) == check()
    assert json.loads((REPORT / "diagnostics.json").read_text()) == diagnose()
    rows, summary = verify_challenge()
    assert len(rows) == 2 * len(challenges()) == 80
    for name, text in outputs(rows, summary).items():
        assert (REPORT / ("challenge-" + name)).read_text() == text
    assert set(challenges()).isdisjoint(fixtures())
    for condition in CONDITIONS:
        for i in range(4):
            mug = challenges()[f"mug-extra-{condition}-{i}"]
            can = challenges()[f"can-extra-{condition}-{i}"]
            assert mug.diameter_mm == can.diameter_mm and mug.offset == can.offset
            assert mug.kind != can.kind and mug.yaw_deg == can.yaw_deg

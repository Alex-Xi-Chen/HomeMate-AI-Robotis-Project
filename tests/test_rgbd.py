"""Regression checks for calibrated RGB-D, ML inference and recorded physical trials."""

from __future__ import annotations

import json
import math
import zipfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from homemate.autonomy.verify import EXPECTED, validate
from homemate.manipulation.scene import TABLE_Z
from homemate.rgbd import audit
from homemate.rgbd.pose import estimate

DOCS = Path(__file__).resolve().parents[1] / "docs/rgbd"


def cylinder(radius, angle, slope=0.01):
    a, z = np.meshgrid(
        np.linspace(0.02, math.pi - 0.02, 48), np.linspace(0.007, 0.110, 25)
    )
    z = z.ravel()
    body = np.column_stack((radius * np.cos(a.ravel()), radius * np.sin(a.ravel()), z))
    if angle is not None:
        handle = np.zeros((65, 3))
        handle[:, 2] = np.linspace(0.026, 0.080, len(handle))
        handle[:, :2] = -(radius + 0.028) * np.array([math.cos(angle), math.sin(angle)])
        body = np.vstack([body, handle])
    body[:, 0] += (body[:, 2] - 0.055) * slope
    return body + [4.812, -2.92, TABLE_Z]


@pytest.mark.parametrize(("radius", "gap"), [(0.038, 84), (0.046, 92)])
def test_metric_pose_and_actuator_limits(radius, gap):
    pose = estimate(cylinder(radius, 0.24), (4.8, -2.91))
    np.testing.assert_allclose(
        pose["xyz"], [4.812, -2.92, TABLE_Z + 0.055], atol=0.0001
    )
    rot = np.asarray(pose["rotation"])
    np.testing.assert_allclose(rot.T @ rot, np.eye(3), atol=1e-8)
    assert np.linalg.det(rot) == pytest.approx(1)
    assert pose["tilt_deg"] == pytest.approx(math.degrees(math.atan(0.01)), abs=0.05)
    assert pose["yaw_rad"] == pytest.approx(0.24, abs=0.002)
    assert pose["gap_mm"] == gap


def test_yaw_observability_and_out_of_bounds():
    station = (4.8, -2.91)
    assert estimate(cylinder(0.042, None), station)["yaw_rad"] is None
    assert estimate(cylinder(0.042, 1.0), station) is None
    assert estimate(cylinder(0.052, 0.1), station) is None
    assert estimate(cylinder(0.042, 0.0, 0.15), station) is None
    assert estimate(cylinder(0.042, 0.0), (4.92, -2.91)) is None
    bad = cylinder(0.042, 0)
    bad[0, 0] = np.nan
    assert estimate(bad, station) is None


def test_pixel_grid_depth_and_cloud_packet():
    pytest.importorskip("open3d")
    from homemate.rgbd.cloud import FOCAL, project
    from homemate.rgbd.transport import FRAME, LAYOUT, pack, unpack

    image = np.zeros((448, 448, 3), dtype=np.uint8)
    depth = np.zeros((448, 448), dtype=np.float32)
    image[200, 226] = [8, 141, 232]
    depth[200, 226] = 0.5
    depth[100, 100] = np.nan
    depth[200, 228] = 3
    xyz, colors = project(image, depth)
    np.testing.assert_allclose(
        xyz, [[2.5 * 0.5 / FOCAL, -23.5 * 0.5 / FOCAL, 0.5]], atol=1e-7
    )
    np.testing.assert_array_equal(colors, [[8, 141, 232]])
    msg = SimpleNamespace(
        fields=[
            SimpleNamespace(name=k, offset=o, datatype=t, count=1) for k, o, t in LAYOUT
        ],
        header=SimpleNamespace(frame_id=FRAME),
        is_bigendian=False,
        height=1,
        width=1,
        row_step=16,
        point_step=16,
        data=pack(xyz, colors),
    )
    xyz2, rgb2 = unpack(msg)
    np.testing.assert_array_equal(xyz, xyz2)
    np.testing.assert_array_equal(colors, rgb2)
    msg.data = pack(-xyz, colors)
    with pytest.raises(ValueError, match="coordinates"):
        unpack(msg)
    msg.header.frame_id = "base_link"
    with pytest.raises(ValueError, match="Malformed"):
        unpack(msg)


def test_fusion_requires_one_white_object_and_both_modalities(monkeypatch):
    pytest.importorskip("open3d")
    pytest.importorskip("torch")
    from homemate.rgbd import perception, pointnet
    from homemate.rgbd.cloud import Instance

    scores = {"clip": 0.98, "pn": 0.99}
    detector = object.__new__(perception.Detector)
    detector.mode, detector.variant, detector.net = "fusion", "msg", object()
    detector.clip = lambda _: {"scores": {"mug": scores["clip"]}}
    monkeypatch.setattr(
        pointnet, "predict", lambda *_: np.array([scores["pn"], 0, 1 - scores["pn"]])
    )
    pts = cylinder(0.042, 0.1)
    white = Instance(pts, np.full(pts.shape, 235, dtype=np.uint8), (125, 65, 310, 360))
    objects = [white]
    monkeypatch.setattr(perception, "split_instances", lambda *_: objects)

    def scan():
        return detector.detect(
            np.zeros((448, 448, 3), dtype=np.uint8), None, None, None, (4.8, -2.91)
        )

    assert scan()["ok"]
    objects.append(white)
    assert scan()["label"] == "ambiguous" and scan()["pose"] is None
    objects.pop()
    for key in scores:
        scores[key] = 0.59
        assert scan()["pose"] is None
        scores[key] = 0.98
    white.rgb[:] = [195, 25, 20]
    assert scan()["pose"] is None
    white.rgb[:] = 235
    white.xyz = cylinder(0.042, None)
    assert scan()["pose"] is None


def test_split_by_geometry_and_all_hashes():
    audit.validate_models(DOCS)
    with np.load(DOCS / "training/visible.npz", allow_pickle=False) as ds:
        assert ds["xyz"].shape == (684, 256, 3)
        assert np.bincount(ds["split"]).tolist() == [432, 108, 144]
        geom = set()
        for group in range(3):
            ids = ds["split"] == group
            keys, counts = np.unique(
                np.stack((ds["label"][ids], ds["diameter"][ids]), 1),
                axis=0,
                return_counts=True,
            )
            assert all(counts == 12) and geom.isdisjoint(map(tuple, keys))
            geom.update(map(tuple, keys))


@pytest.mark.parametrize("variant", ["msg", "ssg"])
def test_recompute_held_out_confusion(variant):
    pytest.importorskip("torch")
    pytest.importorskip("open3d")
    from homemate.rgbd.recheck import classify

    result = classify(DOCS, variant)
    assert result["confusion"] == [[46, 0, 2], [0, 48, 0], [0, 0, 48]]


def test_paired_trials_and_failed_handle():
    rows, report = audit.verify_bench(DOCS / "paired.zip")
    assert report == json.loads((DOCS / "summary.json").read_text())
    assert len(rows) == 92
    assert [r["id"] for r in rows if r["mode"] == "fusion" and not r["correct"]] == [
        "mug-92-1"
    ]
    with zipfile.ZipFile(DOCS / "paired.zip") as z:
        record = json.loads(z.read("fusion/mug-88-0.json"))
    record["series"][-1][4] = 0
    with pytest.raises(ValueError, match="stable hold"):
        audit.check_trial(record, "fusion", "mug-88-0", record["input_sha256"])


def test_missions_and_adaptive_retry():
    with zipfile.ZipFile(DOCS / "delivery.zip") as z:
        assert all(validate(zipfile.Path(z) / n, n)["passed"] for n in EXPECTED)
        result = json.loads(z.read("recovery/result.json"))
        assert result == json.loads((DOCS / "recovery.json").read_text())
        assert [p["gap_mm"] for p in result["grasps"]] == [91.9, 91.8]
        assert len({v["scan"] for v in result["perception"]}) == 4


def test_ssg_delivery_with_ros_and_adaptive_gripper(tmp_path):
    import shutil
    import subprocess
    import sys

    for module in (
        "mujoco",
        "moveit.planning",
        "onnxruntime",
        "tokenizers",
        "torch",
        "open3d",
    ):
        pytest.importorskip(module)
    if not (shutil.which("cc") and Path("runs/clip/model_quantized.onnx").is_file()):
        pytest.skip("Requires cc and the pinned local CLIP model")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "homemate.rgbd",
            "--scenario",
            "nominal",
            "--variant",
            "ssg",
            "--weights",
            "homemate/rgbd/weights",
            "--agent",
            "rules",
            "--out",
            str(tmp_path),
        ],
        check=True,
        timeout=300,
    )
    assert validate(tmp_path / "nominal")["passed"]
    result = json.loads((tmp_path / "nominal/result.json").read_text())
    assert result["perception"][-1]["variant"] == "ssg"
    assert result["grasps"][0]["gap_mm"] == pytest.approx(88.0, abs=1)

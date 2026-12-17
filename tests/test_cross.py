"""Cross-attention, synchronized samples, hold-out protocol, and ROS/MoveIt integration."""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

from homemate.autonomy.verify import validate
from homemate.cross.audit import DOCS, check_training, csv_text, verify
from homemate.cross.protocol import ALL, CLASSES, EXTRA, REFERENCE, valid_observation


def test_shared_views_do_not_cross_splits():
    with np.load(DOCS / "pairs.npz", allow_pickle=False) as ds:
        assert ds["xyz"].shape == (960, 256, 3)
        assert ds["rgb"].shape == (960, 224, 224, 3)
        assert np.bincount(ds["split"]).tolist() == [640, 160, 160]
        assert set(ds["label"]) == set(range(len(CLASSES)))
        for g in np.unique(ds["group"]):
            ids = ds["group"] == g
            assert len(set(ds["split"][ids])) == 1
            assert len(set(ds["diameter"][ids])) == 1
            assert np.bincount(ds["label"][ids]).tolist() == [10] * 4
            for v in range(10):
                sel = ids & (ds["view"] == v)
                assert set(ds["label"][sel]) == set(range(4))
                assert len(np.unique(ds["settings"][sel], axis=0)) == 1


def test_attention_depends_on_each_stream_and_has_gradients():
    torch = pytest.importorskip("torch")
    from homemate.cross.features import DIMS
    from homemate.cross.model import HEADS, CrossFusion

    torch.manual_seed(19)
    torch.set_num_threads(1)
    model = CrossFusion().eval()
    x = [torch.randn(2, *d, requires_grad=True) for d in DIMS]
    logits, maps = model(x)
    assert logits.shape == (2, 4)
    assert maps["cloud_to_image"].shape == (2, HEADS, 11, 50)
    assert maps["image_to_cloud"].shape == (2, HEADS, 50, 11)
    for attn in maps.values():
        torch.testing.assert_close(attn.sum(-1), torch.ones_like(attn[..., 0]))
    assert not torch.allclose(logits, model(x, bypass=True)[0])
    logits.square().sum().backward()
    assert all(t.grad.abs().sum() > 0 for t in x)
    for block in (model.image_reads_cloud, model.cloud_reads_image):
        assert all(
            g.abs().sum() > 0 for g in block.attention.in_proj_weight.grad.chunk(3)
        )
    with pytest.raises(ValueError, match="dimensions"):
        model(x[:-1] + [x[-1][:, :1]])


def test_trial_replay_and_gate_tampering():
    check_training(DOCS)
    rows, report = verify(DOCS / "paired.zip")
    assert len(REFERENCE) == 23 and len(EXTRA) == 32 and len(rows) == 2 * len(ALL)
    assert report == json.loads((DOCS / "summary.json").read_text())
    assert csv_text(rows) == (DOCS / "trials.csv").read_text()
    with zipfile.ZipFile(DOCS / "paired.zip") as z:
        ok = json.loads(z.read("cross/mug-new-93-1.json"))["observation"]
        split = json.loads(z.read("cross/mug-92-1.json"))["observation"]
    assert valid_observation(ok) and ok["ok"]
    assert valid_observation(split) and not split["ok"]
    assert any(c["score"] > 0.8 for c in split["instances"])
    for field, value in [("score", 0.2), ("white_fraction", 0.0), ("accepted", False)]:
        bad = copy.deepcopy(ok)
        item = next(c for c in bad["instances"] if c["accepted"])
        item[field] = value
        assert not valid_observation(bad)
    bad = copy.deepcopy(ok)
    bad["instances"][0]["attention"]["cloud_to_image"][1] = 1.0
    assert not valid_observation(bad)
    bad = copy.deepcopy(ok)
    bad["instances"].append(next(c for c in bad["instances"] if c["accepted"]))
    assert not valid_observation(bad)


def test_real_frozen_features_and_geometry_veto():
    for module in ("onnx", "onnxruntime", "torch", "open3d"):
        pytest.importorskip(module)
    if not Path("runs/clip/model_quantized.onnx").is_file():
        pytest.skip("Requires pinned local CLIP")
    from homemate.cross.features import DIMS
    from homemate.cross.perception import CrossDetector

    model = CrossDetector()
    with np.load(DOCS / "pairs.npz", allow_pickle=False) as data:
        select = (data["split"] == 2) & (data["view"] == 0)
        rgbs = data["rgb"][select][:4]
        points = data["xyz"][select][:4]
    for i, (rgb, xyz) in enumerate(zip(rgbs, points, strict=True)):
        tensors = model.encoders(rgb, xyz)
        assert tuple(t.shape for t in tensors) == DIMS
        dist, maps = model.forward_features(tensors)
        assert max(dist, key=dist.get) == CLASSES[i]
        for scores in maps.values():
            assert sum(scores) == pytest.approx(1, abs=2e-6)


def test_live_delivery(tmp_path):
    for module in (
        "onnx",
        "onnxruntime",
        "torch",
        "open3d",
        "mujoco",
        "moveit.planning",
        "tokenizers",
    ):
        pytest.importorskip(module)
    if not (shutil.which("cc") and Path("runs/clip/model_quantized.onnx").is_file()):
        pytest.skip("Requires C compiler and pinned local CLIP")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "homemate.cross",
            "--scenario",
            "recovery",
            "--agent",
            "rules",
            "--out",
            str(tmp_path),
        ],
        check=True,
        timeout=300,
    )
    result = validate(tmp_path / "recovery")
    assert result["passed"] and result["grasps"] == 2 and result["replans"] == 1

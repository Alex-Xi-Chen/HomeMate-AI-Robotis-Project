"""Re-run both networks and all four perception pipelines from published inputs."""

from __future__ import annotations

import io
import json
import zipfile
from types import SimpleNamespace

import numpy as np

from .audit import IDS, MODES, PUBLISHED, require, validate_models


def classify(folder, variant):
    import torch

    from .pointnet import load_model
    from .train import evaluate

    log = json.loads((folder / "training" / f"{variant}.json").read_text())
    with np.load(folder / "training/visible.npz", allow_pickle=False) as data:
        ids = data["split"] == 2
        points = torch.from_numpy(data["xyz"][ids])
        labels = torch.from_numpy(data["label"][ids])
    result = evaluate(load_model(variant), points, labels)
    require(result["confusion"] == log["test"]["confusion"], f"{variant} test")
    return result


def check_inputs(folder):
    from ..autonomy.scene import STATIONS
    from .cloud import project
    from .perception import Detector

    detectors = {mode: Detector(mode) for mode in MODES}
    count = 0
    color_changes = []
    without_white, without_clip = [], []
    with zipfile.ZipFile(folder / "paired.zip") as archive:
        for name in IDS:
            with np.load(
                io.BytesIO(archive.read(f"inputs/{name}.npz")), allow_pickle=False
            ) as f:
                rgb = f["rgb"]
                xyz, colors = project(rgb, f["depth"])
                np.testing.assert_allclose(xyz, f["xyz"], atol=1e-6)
                np.testing.assert_array_equal(colors, f["colors"])
                x, y, yaw = f["odom"]
            odom = SimpleNamespace(x=x, y=y, yaw=yaw)
            for mode, detector in detectors.items():
                record = json.loads(archive.read(f"{mode}/{name}.json"))
                expected = record["observation"]
                result = detector.detect(rgb, xyz, colors, odom, STATIONS["side"][1])
                require(result["ok"] == expected["ok"], f"{name} {mode} decision")
                if result["ok"]:
                    np.testing.assert_allclose(
                        result["pose"]["xy"], expected["pose"]["xy"], atol=1e-5
                    )
                    require(
                        result["pose"]["gap_mm"] == expected["pose"]["gap_mm"],
                        f"{name} {mode} jaw",
                    )
                for original, actual in zip(
                    expected["instances"], result["instances"], strict=True
                ):
                    require(
                        original["accepted"] == actual["accepted"],
                        f"{name} {mode} instance",
                    )
                    for channel in ("clip", "pointnet"):
                        for label, score in original[channel].items():
                            np.testing.assert_allclose(
                                score, actual[channel][label], atol=1e-4
                            )
                if mode in ("depth", "pointnet"):
                    # Test whether shared fragment association needs chromaticity here.
                    blank = detector.detect(
                        None, xyz, np.zeros_like(colors), odom, STATIONS["side"][1]
                    )
                    if result["pose"] != blank["pose"]:
                        color_changes.append([mode, name])
                if mode == "fusion":
                    # Counterfactual decisions only. No new physical trials.
                    eligible = [
                        i
                        for i in result["instances"]
                        if i["pose"] and i["pose"]["yaw_rad"] is not None
                    ]
                    no_white = [
                        i
                        for i in eligible
                        if min(i["clip"]["mug"], i["pointnet"]["mug"]) >= 0.60
                        and i["score"] >= 0.80
                    ]
                    no_clip = [
                        i
                        for i in eligible
                        if i["white_fraction"] >= 0.60 and i["pointnet"]["mug"] >= 0.65
                    ]
                    if result["ok"] != (len(no_white) == 1):
                        without_white.append(name)
                    if result["ok"] != (len(no_clip) == 1):
                        without_clip.append(name)
                count += 1
    return {
        "reproduced_decisions": count,
        "pose_changes_after_blanking_depth_and_pointnet_colors": color_changes,
        "changed_decisions_without_white_gate": without_white,
        "changed_decisions_using_pointnet_with_white_and_yaw_gates": without_clip,
    }


if __name__ == "__main__":
    validate_models(PUBLISHED)
    print(
        json.dumps(
            {
                "test": {v: classify(PUBLISHED, v) for v in ("msg", "ssg")},
                **check_inputs(PUBLISHED),
            },
            indent=2,
        )
    )

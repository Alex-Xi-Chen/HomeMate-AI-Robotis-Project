"""Re-infer labels, both attention matrices, and grasp decisions from the archived inputs."""

from __future__ import annotations

import io
import json
import zipfile
from types import SimpleNamespace

import numpy as np
import torch

from ..autonomy.scene import STATIONS
from ..rgbd.audit import require
from ..rgbd.cloud import project
from ..rgbd.perception import Detector
from .audit import BASE, DOCS, check_training, inputs
from .perception import CrossDetector
from .protocol import ALL, MODES, THRESHOLD, valid_observation
from .train import evaluate


class Probe(CrossDetector):
    """A second head pass bypasses the residual attention blocks, without moving the arm."""

    def classify(self, rgb, points):
        features = self.encoders(rgb, points)
        batch = [torch.from_numpy(x).unsqueeze(0) for x in features]
        self.bypass.append(float(self.head(batch, bypass=True)[0].softmax(1)[0, 0]))
        return self.forward_features(features)


def held_out(model, folder):
    with np.load(folder / "pairs.npz", allow_pickle=False) as dataset:
        idx = dataset["split"] == 2
        pairs = zip(dataset["rgb"][idx], dataset["xyz"][idx], strict=True)
        features = [model.encoders(image, xyz) for image, xyz in pairs]
        data = (
            [torch.from_numpy(np.stack(x)) for x in zip(*features, strict=True)],
            torch.from_numpy(dataset["label"][idx]),
        )
    log = json.loads((folder / "training.json").read_text())
    reports = {
        "test": evaluate(model.head, data),
        "without_rgb": evaluate(model.head, data, blank=0),
        "without_xyz": evaluate(model.head, data, blank=1),
        "bypass_attention": evaluate(model.head, data, bypass=True),
    }
    for mode, result in reports.items():
        expected = log["test"] if mode == "test" else log["diagnostics"][mode]
        require(result["confusion"] == expected["confusion"], mode)
    return {key: r["correct"] for key, r in reports.items()}


def recheck(folder=DOCS):
    check_training(folder)
    probe = Probe()
    models = {"fusion": Detector("fusion"), "cross": probe}
    result = {"test_correct": held_out(probe, folder)}
    changed = []
    decisions = 0
    instances = 0
    with (
        zipfile.ZipFile(folder / "paired.zip") as archive,
        zipfile.ZipFile(BASE) as base,
    ):
        for name in ALL:
            with np.load(
                io.BytesIO(inputs(archive, base, name)), allow_pickle=False
            ) as data:
                rgb = data["rgb"]
                xyz, colors = project(rgb, data["depth"])
                np.testing.assert_allclose(xyz, data["xyz"], atol=1e-6)
                np.testing.assert_array_equal(colors, data["colors"])
                x, y, yaw = data["odom"]
            probe.bypass = []
            for mode in MODES:
                expected = json.loads(archive.read(f"{mode}/{name}.json"))[
                    "observation"
                ]
                actual = models[mode].detect(
                    rgb,
                    xyz,
                    colors,
                    SimpleNamespace(x=x, y=y, yaw=yaw),
                    STATIONS["side"][1],
                )
                require(
                    valid_observation(actual) and expected["ok"] == actual["ok"],
                    f"{mode} {name} acceptance",
                )
                if actual["ok"]:
                    np.testing.assert_allclose(
                        expected["pose"]["xy"], actual["pose"]["xy"], atol=1e-5
                    )
                    require(
                        actual["pose"]["gap_mm"] == expected["pose"]["gap_mm"],
                        "jaw target",
                    )
                for a, b in zip(
                    actual["instances"], expected["instances"], strict=True
                ):
                    require(
                        a["accepted"] == b["accepted"] and a["points"] == b["points"],
                        "instance",
                    )
                    np.testing.assert_allclose(a["score"], b["score"], atol=1e-4)
                    if mode == "cross":
                        for key in ("attention", "probabilities"):
                            for k in b[key]:
                                np.testing.assert_allclose(
                                    a[key][k], b[key][k], atol=1e-4
                                )
                        instances += 1
                decisions += 1
                if mode == "cross":
                    allow = [
                        c
                        for c, s in zip(actual["instances"], probe.bypass, strict=True)
                        if c["pose"]
                        and c["pose"]["yaw_rad"] is not None
                        and c["white_fraction"] >= 0.6
                        and s >= THRESHOLD
                    ]
                    if (len(allow) == 1) != actual["ok"]:
                        changed.append(name)
    result.update(
        reproduced_decisions=decisions,
        attention_summaries_checked=instances,
        different_decisions_if_bypassing_attention=changed,
    )
    return result


if __name__ == "__main__":
    print(json.dumps(recheck(), indent=2))

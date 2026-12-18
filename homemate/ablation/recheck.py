"""Re-infer from archived RGB-D, including all six checkpoints. CPU only."""

import json
import time
import zipfile
from types import SimpleNamespace

import numpy as np
import torch

from ..autonomy.scene import STATIONS
from ..cross.features import Encoders
from ..cross.protocol import CLASSES, valid_observation
from ..rgbd.audit import require
from ..rgbd.cloud import project
from .archive import decode, digest
from .audit import training
from .challenge import challenges
from .perception import AlignedDetector
from .protocol import MODES, REPORT, SEEDS
from .scene import fixtures


def compare(obs, actual):
    require(valid_observation(actual) and actual["ok"] == obs["ok"], "Decision changed")
    for a, b in zip(obs["instances"], actual["instances"], strict=True):
        require(
            a["accepted"] == b["accepted"]
            and a["points"] == b["points"]
            and a["bbox"] == b["bbox"],
            "Instance changed",
        )
        if a["accepted"]:
            np.testing.assert_allclose(a["pose"]["xy"], b["pose"]["xy"], atol=1e-5)
            require(a["pose"]["gap_mm"] == b["pose"]["gap_mm"], "Jaw changed")
        for key in a["attention"]:
            np.testing.assert_allclose(
                a["attention"][key], b["attention"][key], atol=1e-4
            )
        for s in a["members"]:
            for k in CLASSES:
                np.testing.assert_allclose(
                    a["members"][s][k], b["members"][s][k], atol=1e-4
                )


@torch.inference_mode()
def recheck():
    training()
    torch.set_num_threads(1)
    encoders = Encoders()
    models = {m: AlignedDetector(m, encoders=encoders) for m in MODES}
    with np.load(REPORT / "pairs.npz", allow_pickle=False) as ds:
        sel = ds["split"] == 2
        examples = [
            (*encoders(rgb, xyz), matrix)
            for rgb, xyz, matrix in zip(
                ds["rgb"][sel], ds["xyz"][sel], ds["matrix"][sel], strict=True
            )
        ]
    batch = [torch.from_numpy(np.stack(items)) for items in zip(*examples, strict=True)]
    with np.load(REPORT / "predictions.npz", allow_pickle=False) as ref:
        for mode in MODES:
            for seed, net in zip(SEEDS, models[mode].heads, strict=True):
                probs = net(batch)[0].softmax(1).numpy()
                np.testing.assert_allclose(probs, ref[f"{mode}_{seed}"], atol=1e-4)
    extra_instances = 0
    with zipfile.ZipFile(REPORT / "challenge.zip") as archive:
        for name in challenges():
            rgb, depth, odom, sha = decode(archive, name)
            pose = SimpleNamespace(x=odom[0], y=odom[1], yaw=odom[2])
            xyz, colors = project(rgb, depth)
            require(digest(rgb, depth, xyz, colors) == sha, "Challenge cloud changed")
            pair = json.loads(archive.read(name + ".json"))
            for mode in MODES:
                actual = models[mode].detect(
                    rgb, xyz, colors, pose, STATIONS["side"][1]
                )
                compare(pair[mode]["observation"], actual)
                extra_instances += len(actual["instances"])
    times = {m: [] for m in MODES}
    instances = 0
    with (
        zipfile.ZipFile(REPORT / "paired.zip") as z,
        zipfile.ZipFile(REPORT / "locked.zip") as locked,
    ):
        for i, name in enumerate(fixtures()):
            rgb, depth, odom, sha = decode(z, name)
            pose = SimpleNamespace(x=odom[0], y=odom[1], yaw=odom[2])
            for mode in MODES if i % 2 == 0 else reversed(MODES):
                start = time.perf_counter_ns()
                xyz, colors = project(rgb, depth)
                actual = models[mode].detect(
                    rgb, xyz, colors, pose, STATIONS["side"][1]
                )
                times[mode].append((time.perf_counter_ns() - start) / 1e6)
                require(
                    digest(rgb, depth, xyz, colors) == sha,
                    "Reconstructed cloud changed",
                )
                obs = json.loads(z.read(f"{mode}/{name}.json"))["observation"]
                compare(obs, actual)
                compare(
                    json.loads(locked.read(name + ".json"))[mode]["observation"], actual
                )
                instances += len(obs["instances"])
    latency = {
        m: {
            "median_ms": float(np.median(ts)),
            "p95_ms": float(np.percentile(ts, 95)),
            "times_ms": ts,
        }
        for m, ts in times.items()
    }
    return {
        "test_predictions": len(examples) * len(MODES) * len(SEEDS),
        "primary_inferences": sum(map(len, times.values())),
        "verified_action_records": 2 * sum(map(len, times.values()))
        + len(MODES) * len(challenges()),
        "challenge_inferences": len(MODES) * len(challenges()),
        "challenge_instance_scores_and_maps": extra_instances,
        "instance_scores_and_maps": instances,
        "order": list(fixtures()),
        "latency": latency,
    }


if __name__ == "__main__":
    report = recheck()
    (REPORT / "recheck.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    print({k: v for k, v in report.items() if isinstance(v, int)})

"""Frozen feature extractors. Labels and decision scores are never model inputs."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import numpy as np
import torch

from ..embodied.fetch import DEFAULT_DIR, FILES, ensure_model
from ..embodied.vision import preprocess
from ..rgbd.pointnet import WEIGHTS, load_model

PATCHES = "/vision_model/encoder/layers.10/Add_1_output_0"
KEYS = ("image", "patches", "shape", "groups")
DIMS = ((512,), (49, 768), (192,), (10, 99))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def backbones():
    return {"clip": FILES["onnx/model_quantized.onnx"], "msg": sha(WEIGHTS / "msg.npz")}


def visual_graph(folder):
    """Expose patch features in memory and omit the unused text tower."""
    import onnx
    from onnx.utils import Extractor

    ensure_model(folder)
    model = onnx.load(folder / "model_quantized.onnx")
    if not any(PATCHES in n.output for n in model.graph.node):
        raise ValueError("Missing CLIP ViT layer 11")
    model.graph.output.append(
        onnx.helper.make_tensor_value_info(
            PATCHES, onnx.TensorProto.FLOAT, ["image_batch_size", 50, 768]
        )
    )
    return (
        Extractor(model)
        .extract_model(["pixel_values"], ["image_embeds", PATCHES])
        .SerializeToString()
    )


class Encoders:
    def __init__(self, folder=DEFAULT_DIR):
        import onnxruntime as ort

        ort.disable_telemetry_events()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        self.clip = ort.InferenceSession(
            visual_graph(folder), opts, providers=["CPUExecutionProvider"]
        )
        self.net = load_model("msg").requires_grad_(False)

    @torch.inference_mode()
    def __call__(self, rgb, xyz):
        image, patches = self.clip.run(
            ["image_embeds", PATCHES], {"pixel_values": preprocess(rgb)}
        )
        points = torch.as_tensor(xyz, dtype=torch.float32).unsqueeze(0)
        local, features, shape = self.net.features(points)
        groups = torch.cat((local, features), dim=1).transpose(1, 2)
        result = (image[0], patches[0, 1:], shape[0].numpy(), groups[0].numpy())
        if any(
            t.shape != d or not np.isfinite(t).all()
            for t, d in zip(result, DIMS, strict=True)
        ):
            raise ValueError("Invalid frozen feature tensor")
        return result


def cache(data, out):
    enc = Encoders()
    with np.load(data, allow_pickle=False) as ds:
        rgb, xyz = ds["rgb"], ds["xyz"]
    arrays = {
        k: np.empty((len(xyz), *d), dtype=np.float32)
        for k, d in zip(KEYS, DIMS, strict=True)
    }
    for i, (pixels, cloud) in enumerate(zip(rgb, xyz, strict=True)):
        for key, feature in zip(KEYS, enc(pixels, cloud), strict=True):
            arrays[key][i] = feature
        if i % 80 == 79:
            print(i + 1, "paired features", flush=True)
    out.parent.mkdir(exist_ok=True, parents=True)
    np.savez(out, data_sha=sha(data), **backbones(), **arrays)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("runs/cross/pairs.npz"))
    p.add_argument("--out", type=Path, default=Path("runs/cross/features.npz"))
    args = p.parse_args()
    cache(args.data, args.out)

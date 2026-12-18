"""Losslessly archive the sensor observations, paired trial logs and replay traces."""

from __future__ import annotations

import hashlib
import io
import math
import zipfile

import numpy as np

from ..rgbd.audit import require
from .protocol import MODES, REPORT, RUNS
from .scene import fixtures


def arrays(rgb, depth):
    """Independent vectorized check of the calibrated Open3D back-projection."""
    z = depth[::2, ::2]
    v, u = np.where(np.isfinite(z) & (z >= 0.08) & (z < 0.78))
    d = z[v, u].astype(float)
    focal = 112 / math.tan(math.radians(16))
    xyz = np.column_stack(
        ((u - 111.75) * d / focal, (v - 111.75) * d / focal, d)
    ).astype("<f4")
    return xyz, rgb[v * 2, u * 2]


def digest(rgb, depth, xyz, colors):
    return hashlib.sha256(
        rgb.tobytes() + depth.tobytes() + xyz.tobytes() + colors.tobytes()
    ).hexdigest()


def encode(frame):
    # Integer differences on the bit patterns preserve *every* float32 depth bit.
    rgb, depth = frame["rgb"], frame["depth"]
    require(
        digest(rgb, depth, *arrays(rgb, depth)) == str(frame["sha"]),
        "Projection mismatch",
    )
    bits = depth.view("<u4")
    diff = np.diff(bits, axis=0, prepend=np.zeros_like(bits[:1]))
    out = io.BytesIO()
    np.savez_compressed(
        out, rgb=rgb, depth_delta=diff, odom=frame["odom"], sha=frame["sha"]
    )
    return out.getvalue()


def decode(archive, name):
    with np.load(
        io.BytesIO(archive.read(f"inputs/{name}.npz")), allow_pickle=False
    ) as data:
        depth = np.cumsum(data["depth_delta"], axis=0, dtype="<u4").view("<f4")
        rgb, odom = data["rgb"], data["odom"]
        require(
            rgb.shape == (448, 448, 3)
            and depth.shape == (448, 448)
            and np.isfinite(odom).all(),
            "Invalid frame",
        )
        sha = digest(rgb, depth, *arrays(rgb, depth))
        require(sha == str(data["sha"]), "Invalid frame hash")
    return rgb, depth, odom, sha


def trace(archive, mode, name):
    with np.load(
        io.BytesIO(archive.read(f"{mode}/{name}.npz")), allow_pickle=False
    ) as data:
        return data["qpos"]


def pack(folder=RUNS, path=REPORT / "paired.zip"):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name in fixtures():
            key = f"inputs/{name}.npz"
            with np.load(folder / key, allow_pickle=False) as frame:
                z.writestr(key, encode(frame), compress_type=zipfile.ZIP_STORED)
            for mode in MODES:
                for kind in ("npz", "json"):
                    key = f"{mode}/{name}.{kind}"
                    z.write(folder / key, key)


if __name__ == "__main__":
    pack()

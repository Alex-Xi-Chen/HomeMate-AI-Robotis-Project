"""Shared lossless RGB-D format for both closed-loop and stationary trials."""

from __future__ import annotations

from types import SimpleNamespace
from zipfile import ZIP_STORED

from ..ablation.archive import arrays, decode, digest, encode
from ..autonomy.scene import STATIONS
from ..rgbd.audit import require


def archive_frame(z, key, frame, rgb, depth, xyz, colors):
    sha = digest(rgb, depth, xyz, colors)
    payload = encode({"rgb": rgb, "depth": depth, "odom": frame["odom"], "sha": sha})
    z.writestr(f"inputs/{key}.npz", payload, compress_type=ZIP_STORED)


def compare(actual, expected, key):
    if isinstance(actual, dict):
        require(actual.keys() == expected.keys(), key)
        for field in actual:
            compare(actual[field], expected[field], key + "." + field)
    elif isinstance(actual, list):
        for a, b in zip(actual, expected, strict=True):
            compare(a, b, key)
    elif isinstance(actual, float):
        require(abs(actual - expected) < 2e-5, key)
    else:
        require(actual == expected, key)


def check_frame(z, key, frame, detector=None):
    rgb, depth, odom, sha = decode(z, key)
    require(odom.tolist() == frame["odom"], "RGB-D pose")
    xyz, colors = arrays(rgb, depth)
    require(len(xyz) == frame["cloud_points"] > 0, "cloud size")
    if detector is not None:
        from ..rgbd.cloud import project

        xyz, colors = project(rgb, depth)
        require(digest(rgb, depth, xyz, colors) == sha, "Open3D projection")
        state = SimpleNamespace(
            x=odom[0], y=odom[1], yaw=odom[2], time_s=frame["stamp"]
        )
        detector.camera = frame["view"]
        found = detector.detect(rgb, xyz, colors, state, STATIONS[frame["target"]][1])
        found.pop("latency_ms")
        compare(found, {k: frame[k] for k in found}, key)
    return sha

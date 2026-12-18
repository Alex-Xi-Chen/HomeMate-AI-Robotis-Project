"""Front optical frame (+x right, +y down, +z forward) to the odom frame."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import open3d as o3d

from ..manipulation.scene import TABLE_Z

SIDE = 448
FOCAL = 224 / math.tan(math.radians(16))
LABELS = ("mug", "apple", "can")
POINTS = 256


def capture(sim, renderer, *, camera="front_rgb"):
    import mujoco as mj

    options = mj.MjvOption()
    options.flags[mj.mjtVisFlag.mjVIS_RANGEFINDER] = False
    renderer.update_scene(sim.data, camera=camera, scene_option=options)
    rgb = renderer.render().copy()
    renderer.enable_depth_rendering()
    try:
        depth = renderer.render().copy()
    finally:
        renderer.disable_depth_rendering()
    return rgb, depth


def project(rgb, depth):
    """Back-project registered RGB and metric depth with Open3D, decimation 2."""
    if (
        rgb.shape != (SIDE, SIDE, 3)
        or rgb.dtype != np.uint8
        or depth.shape != (SIDE, SIDE)
        or depth.dtype != np.float32
    ):
        raise ValueError("Invalid RGB-D calibration")
    z = depth[::2, ::2].copy()
    z[~np.isfinite(z) | (z < 0.08)] = 0
    geom = o3d.geometry
    image = geom.RGBDImage.create_from_color_and_depth(
        geom.Image(rgb[::2, ::2].copy()),
        geom.Image(z),
        depth_scale=1.0,
        depth_trunc=0.78,
        convert_rgb_to_intensity=False,
    )
    k = o3d.camera.PinholeCameraIntrinsic(
        SIDE // 2, SIDE // 2, FOCAL / 2, FOCAL / 2, 111.75, 111.75
    )
    cloud = geom.PointCloud.create_from_rgbd_image(image, k)
    xyz = np.asarray(cloud.points, dtype=np.float32)
    return xyz, np.rint(np.asarray(cloud.colors) * 255).astype(np.uint8)


def to_world(xyz, odom):
    if hasattr(odom, "optical_to_world"):
        return odom.optical_to_world(xyz)
    c, s = math.cos(odom.yaw), math.sin(odom.yaw)
    centre = [odom.x + 0.12 * c - 0.096 * s, odom.y + 0.12 * s + 0.096 * c, 0.434]
    angle = odom.yaw - math.atan(0.24)
    ca, sa = math.cos(angle), math.sin(angle)
    axes = np.array([[sa, -ca, 0], [0, 0, -1], [ca, sa, 0]])
    return xyz @ axes + centre


@dataclass
class Instance:
    xyz: np.ndarray
    rgb: np.ndarray
    bbox: tuple[int, int, int, int]

    def sample(self):
        # Keep the metric cloud intact for fitting and normalize a separate copy.
        idx = np.random.default_rng(52).choice(
            len(self.xyz), POINTS, replace=len(self.xyz) < POINTS
        )
        return self.xyz[idx].astype(np.float32)


def split_instances(xyz, rgb, odom, centre):
    """Remove the calibrated table and rear panel, cluster disjoint foreground."""
    world = to_world(xyz, odom)
    mask = (
        (np.abs(world[:, 0] - centre[0]) < 0.20)
        & (np.abs(world[:, 1] - centre[1]) < 0.12)
        & (world[:, 2] > TABLE_Z + 0.006)
        & (world[:, 2] < TABLE_Z + 0.18)
    )
    if not mask.any():
        return []
    cloud = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(world[mask]))
    cloud.colors = o3d.utility.Vector3dVector(rgb[mask].astype(float) / 255)
    cloud = cloud.voxel_down_sample(0.003)
    groups = np.asarray(cloud.cluster_dbscan(0.009, min_points=6, print_progress=False))
    points = np.asarray(cloud.points)
    colors = np.rint(np.asarray(cloud.colors) * 255).astype(np.uint8)
    # Reproject voxel centres for instance-level CLIP crops.
    origin = to_world(np.zeros((1, 3)), odom)[0]
    axes = to_world(np.eye(3), odom) - origin
    # The visible surfaces of a handle and a cylinder can be separated in depth.
    # Associate only small, raised fragments touching a larger silhouette of
    # similar chromaticity. Never join two clusters resting on the table.
    optical = (points - origin) @ axes.T
    pixels = optical[:, :2] / optical[:, 2:] * FOCAL + 223.5
    labels = sorted(set(groups) - {-1}, key=lambda i: -(groups == i).sum())
    for i in labels:
        fragment = groups == i
        n = fragment.sum()
        if n < 24 or n > 420 or points[fragment, 2].min() < TABLE_Z + 0.011:
            continue
        uv = pixels[fragment]

        def chroma(index):
            color = np.mean(colors[index], axis=0)
            return color / max(color.sum(), 1.0)

        candidates = []
        for j in labels:
            large = groups == j
            if large.sum() < 3 * n or points[large, 2].min() > TABLE_Z + 0.013:
                continue
            if np.linalg.norm(chroma(large) - chroma(fragment)) > 0.13:
                continue
            main = pixels[large]
            gap = np.maximum(main.min(0) - uv.max(0), uv.min(0) - main.max(0))
            if gap.max() > 12:
                continue
            distances = cloud.select_by_index(
                np.flatnonzero(fragment)
            ).compute_point_cloud_distance(cloud.select_by_index(np.flatnonzero(large)))
            if min(distances) < 0.055:
                candidates.append((min(distances), j))
        if candidates:
            groups[fragment] = min(candidates)[1]
    result = []
    for i in sorted(set(groups) - {-1}):
        pts = points[groups == i]
        if len(pts) < 115:
            continue
        opt = (pts - origin) @ axes.T
        uv = opt[:, :2] / opt[:, 2:] * FOCAL + 223.5
        lo, hi = np.floor(uv.min(0)).astype(int), np.ceil(uv.max(0)).astype(int)
        result.append(Instance(pts, colors[groups == i], tuple(map(int, (*lo, *hi)))))
    return sorted(result, key=lambda obj: obj.bbox[0])

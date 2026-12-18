"""Timestamp-checked RGB, 32FC1 depth, intrinsics and XYZ/RGB over native ROS 2."""

from __future__ import annotations

import numpy as np

from .cloud import FOCAL, SIDE, capture, project

FRAME = "front_rgb_optical"
DTYPE = np.dtype([("xyz", "<f4", (3,)), ("rgb", "<u4")])
LAYOUT = (("x", 0, 7), ("y", 4, 7), ("z", 8, 7), ("rgb", 12, 6))


def pack(xyz, rgb):
    data = np.empty(len(xyz), dtype=DTYPE)
    data["xyz"] = xyz
    r, g, b = rgb.astype(np.uint32).T
    data["rgb"] = r << 16 | g << 8 | b
    return data.tobytes()


def unpack(msg, *, frame=FRAME):
    fields = tuple((f.name, f.offset, f.datatype) for f in msg.fields)
    if (
        msg.header.frame_id != frame
        or msg.is_bigendian
        or msg.height != 1
        or fields != LAYOUT
        or any(f.count != 1 for f in msg.fields)
        or msg.point_step != 16
        or msg.row_step != 16 * msg.width
        or len(msg.data) != msg.row_step
    ):
        raise ValueError("Malformed PointCloud2")
    values = np.frombuffer(msg.data, dtype=DTYPE)
    xyz = values["xyz"].copy()
    if not np.isfinite(xyz).all() or np.any(xyz[:, 2] <= 0):
        raise ValueError("Invalid point coordinates")
    colors = (
        (values["rgb"][:, None] >> np.array([16, 8, 0], dtype=np.uint32)) & 255
    ).astype(np.uint8)
    return xyz, colors


class RGBDTopics:
    def __init__(self, base, physics):
        from sensor_msgs.msg import CameraInfo, Image, PointCloud2

        self.base = base
        self.physics = physics
        self.depth = physics.node.create_publisher(Image, "camera/depth/image_raw", 1)
        self.info = physics.node.create_publisher(CameraInfo, "camera/camera_info", 1)
        self.cloud = physics.node.create_publisher(PointCloud2, "camera/points", 1)
        self.data = {}
        for topic, typ in [
            ("camera/depth/image_raw", Image),
            ("camera/camera_info", CameraInfo),
            ("camera/points", PointCloud2),
        ]:
            base.counts[topic] = 0

            def receive(msg, key=topic):
                self.data[key] = msg
                base.counts[key] += 1

            base.node.create_subscription(typ, topic, receive, 1)
        base.wait(
            lambda: all(
                pub.get_subscription_count()
                for pub in (self.depth, self.info, self.cloud)
            ),
            5,
        )

    def read(self, *, camera="front_rgb"):
        import mujoco as mj
        from rclpy.time import Time
        from sensor_msgs.msg import CameraInfo, Image, PointCloud2, PointField
        from std_msgs.msg import Header

        self.data.clear()
        sim = self.physics.sim
        frame = camera + "_optical"
        header = Header(frame_id=frame, stamp=Time(seconds=sim.data.time).to_msg())
        with mj.Renderer(sim.model, width=SIDE, height=SIDE) as renderer:
            rgb, depth = capture(sim, renderer, camera=camera)
        xyz, colors = project(rgb, depth)
        self.physics.camera.publish(
            Image(
                header=header,
                width=SIDE,
                height=SIDE,
                encoding="rgb8",
                step=3 * SIDE,
                data=rgb.tobytes(),
            )
        )
        self.depth.publish(
            Image(
                header=header,
                width=SIDE,
                height=SIDE,
                encoding="32FC1",
                step=4 * SIDE,
                data=depth.astype("<f4").tobytes(),
            )
        )
        k = [FOCAL, 0.0, 223.5, 0.0, FOCAL, 223.5, 0.0, 0.0, 1.0]
        self.info.publish(
            CameraInfo(
                header=header,
                width=SIDE,
                height=SIDE,
                k=k,
                p=[FOCAL, 0.0, 223.5, 0.0, 0.0, FOCAL, 223.5, 0.0, 0.0, 0.0, 1.0, 0.0],
                r=np.eye(3).flatten().tolist(),
                distortion_model="plumb_bob",
                d=[0.0] * 5,
            )
        )
        fields = [
            PointField(name=name, offset=offset, datatype=typ, count=1)
            for name, offset, typ in LAYOUT
        ]
        self.cloud.publish(
            PointCloud2(
                header=header,
                height=1,
                width=len(xyz),
                fields=fields,
                is_bigendian=False,
                point_step=16,
                row_step=16 * len(xyz),
                is_dense=True,
                data=pack(xyz, colors),
            )
        )
        self.base.wait(
            lambda: len(self.data) == 3 and "camera/image_raw" in self.base.messages, 5
        )
        if any(
            msg.header != header
            for msg in [*self.data.values(), self.base.messages["camera/image_raw"]]
        ) or not np.allclose(self.data["camera/camera_info"].k, k):
            raise ValueError("Mismatched RGB-D data")
        d = self.data["camera/depth/image_raw"]
        if (
            d.encoding != "32FC1"
            or d.step != 4 * SIDE
            or d.is_bigendian
            or (d.height, d.width) != (SIDE, SIDE)
        ):
            raise ValueError("Malformed depth image")
        return (
            self.base.image(),
            np.frombuffer(d.data, dtype="<f4").reshape(SIDE, SIDE),
            *unpack(self.data["camera/points"], frame=frame),
        )

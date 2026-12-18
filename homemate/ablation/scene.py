"""Physical foreground occluder, mixed illumination and two neighbouring cartons."""

import random
from dataclasses import dataclass
from xml.etree import ElementTree as ET

from ..autonomy.scene import STATIONS, Scenario
from ..manipulation.model import vector
from ..manipulation.scene import TABLE_Z
from .protocol import CONDITIONS, N_NEG, N_POS


@dataclass(frozen=True)
class Layout(Scenario):
    condition: str = "clean"
    style: int = 0
    occlusion: float = 0.5

    @property
    def worktop_boxes(self):
        if self.condition not in CONDITIONS or self.mug != "side":
            raise ValueError("Invalid side table setup")
        items = ()
        if self.condition in ("occlusion", "combined"):
            items += ("screen",)
        if self.condition in ("clutter", "combined"):
            items += ("carton", "parcel")
        return items

    def decorate(self, root):
        world = root.find("worldbody")
        x, y = STATIONS[self.mug][1]
        style = self.style
        if self.condition in ("lighting", "combined"):
            # Side light, backlight, low fill and a cool spotlight, in cycles.
            ambient, fill, side, back, rgb = (
                (0.28, 0.31, 0.38, 0.14, (0.87, 0.64, 0.43)),
                (0.20, 0.33, -0.40, -0.26, (0.76, 0.84, 1.0)),
                (0.23, 0.24, -0.48, 0.16, (0.45, 0.40, 0.34)),
                (0.39, 0.47, -0.26, 0.22, (0.46, 0.60, 0.88)),
            )[style % 4]
            head = root.find("visual/headlight")
            head.set("ambient", vector((ambient,) * 3))
            head.set("diffuse", vector((fill,) * 3))
            world.find("light").set("diffuse", ".09 .09 .10")
            ET.SubElement(
                world,
                "light",
                pos=vector((x + side, y + back, 0.68)),
                dir=vector((-side, -back, -0.24)),
                castshadow="true",
                diffuse=vector(rgb),
                cutoff="33",
                exponent="7",
            )
        amount = self.occlusion
        boxes = {
            "screen": (
                0.060 + 0.65 * self.offset - 0.019 * amount,
                0.136,
                0.009 + 0.006 * amount,
                0.011,
                0.058 + 0.045 * amount,
                ".18 .43 .41 1",
            ),
            "carton": (
                0.103 + 0.003 * (style % 3),
                -0.031 + 0.013 * (style % 4),
                0.024,
                0.023,
                0.083 + 0.012 * (style % 4),
                ".94 .62 .10 1",
            ),
            "parcel": (
                -0.110,
                -0.078 + 0.007 * (style % 3),
                0.026,
                0.021,
                0.116 - 0.015 * (style % 3),
                ".89 .91 .97 1" if style % 2 else ".08 .35 .77 1",
            ),
        }
        for name in self.worktop_boxes:
            dx, dy, a, b, h, color = boxes[name]
            ET.SubElement(
                world,
                "geom",
                type="box",
                name=name,
                pos=vector((x + dx, y + dy, TABLE_Z + h / 2)),
                size=vector((a, b, h / 2)),
                rgba=color,
            )


def fixtures():
    """Independent held-out geometries for each condition. Order precedes scoring."""
    rng = random.Random(90291)
    cases = {}
    for condition in CONDITIONS:
        for i in range(N_POS + N_NEG):
            tag, kind, color = "mug", "mug", "white"
            if i >= N_POS:
                j = i - N_POS
                if j < 4:
                    tag = color = ("blue", "red", "green", "yellow")[j]
                elif j < 7:
                    tag = kind = "can"
                else:
                    tag = kind = "apple"
                    color = "red"
            cases[f"{tag}-{condition}-{i:02d}"] = Layout(
                "side",
                condition=condition,
                style=i,
                occlusion=rng.uniform(0.08, 0.93),
                kind=kind,
                color=color,
                decoy=False,
                offset=rng.uniform(-0.017, 0.019),
                yaw_deg=rng.uniform(-24, 24),
                diameter_mm=rng.uniform(77, 93),
                handle_scale=rng.uniform(0.83, 1.16),
            )
    return cases

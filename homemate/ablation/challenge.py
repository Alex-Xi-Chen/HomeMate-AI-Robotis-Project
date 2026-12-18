"""Exploratory, post-hoc short handles versus sealed cans with a side latch."""

from __future__ import annotations

import argparse
import random
from dataclasses import dataclass
from xml.etree import ElementTree as ET

from ..manipulation.model import vector
from .locked import run
from .protocol import CONDITIONS, RUNS
from .scene import Layout

OUT = RUNS.parent / "challenge"


@dataclass(frozen=True)
class Lookalike(Layout):
    def decorate(self, root):
        super().decorate(root)
        if self.kind == "can":
            # A solid metal catch. The lid remains closed, with no mug handle.
            body = root.find("worldbody/body[@name='cup']")
            a = 0.016 * self.handle_scale
            ET.SubElement(
                body,
                "geom",
                type="box",
                name="latch",
                mass=".006",
                pos=vector((-0.0005 - self.diameter_mm / 2000 - a, 0, 0.022)),
                size=vector((a + 0.001, 0.006, 0.006 + 0.003 * (self.style % 3))),
                rgba=".76 .78 .81 1",
            )


def challenges():
    rng = random.Random(12671)
    cases = {}
    for c in CONDITIONS:
        for i in range(4):
            options = {
                "condition": c,
                "style": i,
                "occlusion": rng.uniform(0.15, 0.90),
                "offset": rng.uniform(-0.013, 0.017),
                "yaw_deg": rng.uniform(-21, 15),
                "diameter_mm": rng.uniform(79, 92),
                "handle_scale": rng.uniform(0.5, 0.73),
            }
            for kind in ("mug", "can"):
                cases[f"{kind}-extra-{c}-{i}"] = Lookalike(
                    "side", decoy=False, kind=kind, **options
                )
    return cases


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--shard", type=int, default=0)
    p.add_argument("--shards", type=int, default=1)
    a = p.parse_args()
    from ..rgbd.benchmark import setup

    setup(OUT)
    run(a.shard, a.shards, out=OUT, cases=challenges())

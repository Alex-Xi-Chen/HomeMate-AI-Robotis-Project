"""Tessellate the Rev B solids once and export both assemblies for Blender."""

import gzip
import json
from pathlib import Path

from .model import poses


def export():
    # CadQuery is in millimetres. Blender expects metres for points and translations.
    mesh = {}
    scenes = []
    for posture in poses():
        parts = []
        for p in posture:
            if p.code not in mesh:
                v, f = p.solid.tessellate(0.055, 0.085)
                mesh[p.code] = (
                    [[round(c / 1000, 8) for c in pt.toTuple()] for pt in v],
                    f,
                )
            t = p.loc.wrapped.Transformation()
            m = [
                [t.Value(i, j) / (1000 if j == 4 else 1) for j in range(1, 5)]
                for i in range(1, 4)
            ]
            parts.append((p.code, m))
        scenes.append(parts)
    target = Path("runs/studio/scene.json.gz")
    target.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(target, "wt", compresslevel=3) as output:
        json.dump([mesh, scenes], output, separators=(",", ":"))
    print(f"{target}  {len(mesh)} meshes, {[len(scene) for scene in scenes]} instances")


if __name__ == "__main__":
    export()

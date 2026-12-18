"""After evaluation only, measure how many mug pixels the foreground screen hides."""

from __future__ import annotations

import json
import os
import zipfile

import numpy as np

from ..autonomy.scene import Twin
from .archive import trace
from .protocol import REPORT
from .scene import fixtures


def measure(case, qpos):
    import mujoco as mj

    sim = Twin(case, parked=True)
    sim.data.qpos[:] = qpos
    mj.mj_forward(sim.model, sim.data)
    opt = mj.MjvOption()
    opt.flags[mj.mjtVisFlag.mjVIS_RANGEFINDER] = False
    cup = np.flatnonzero(sim.model.geom_bodyid == sim.model.body("cup").id)
    with mj.Renderer(sim.model, width=448, height=448) as r:
        r.enable_segmentation_rendering()

        def mask():
            r.update_scene(sim.data, camera="front_rgb", scene_option=opt)
            seg = r.render()
            return (seg[:, :, 1] == int(mj.mjtObj.mjOBJ_GEOM)) & np.isin(
                seg[:, :, 0], cup
            )

        visible = mask()
        sim.model.geom("screen").rgba[-1] = 0.0
        full = mask()
    if not full.any():
        raise ValueError("Target not visible")
    return {
        "without_screen_px": int(full.sum()),
        "with_screen_px": int(visible.sum()),
        "fraction_hidden": float((full & ~visible).sum() / full.sum()),
    }


def measure_all():
    values = {}
    with zipfile.ZipFile(REPORT / "paired.zip") as z:
        for name, case in fixtures().items():
            if name.startswith("mug-") and "screen" in case.worktop_boxes:
                values[name] = measure(case, trace(z, "cross", name)[0])
    (REPORT / "visibility.json").write_text(json.dumps(values, indent=2) + "\n")
    print(np.percentile([v["fraction_hidden"] for v in values.values()], [0, 50, 100]))


if __name__ == "__main__":
    os.environ.setdefault("MUJOCO_GL", "egl")
    measure_all()

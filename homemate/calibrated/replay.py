"""Re-render two measured trajectories, aligning phases without inventing states."""

from __future__ import annotations

import argparse
import hashlib
import json
from zipfile import ZipFile

from PIL import Image

from ..ablation.panels import page
from ..autonomy.scene import Twin
from ..dispatch.replay import COLORS, DROP, PICK, SKILLS, pose
from ..manipulation.replay import SOFT, TEXT
from ..rgbd.audit import require
from . import OUT
from .archive import ARCHIVES
from .scenes import layouts

KEYS = ("dusk-express", "shelf-delicate")
LABELS = ("暮色混放  /  加急", "后沿窄道  /  轻拿")
FRAMES = OUT / "frames"
STAGES = list(
    zip(PICK + DROP, (44, 42, 40, 42, 24, 90, 24, 24, 22, 28, 16, 28, 16), strict=True)
)


def inputs(key, live=False):
    paths = [f"{key}/{file}" for file in ("result.json", "trace.jsonl")]
    if live:
        data = [(OUT / "after" / "auto" / path).read_bytes() for path in paths]
    else:
        with ZipFile(ARCHIVES["after"]) as z:
            data = [z.read(path) for path in paths]
    result = json.loads(data[0])
    require(
        result["delivered"] and result["team"]["controller"] == "auto",
        "missing delivery",
    )
    return (
        result,
        [json.loads(s) for s in data[1].splitlines()],
        hashlib.sha256(b"".join(data)).hexdigest(),
    )


def samples(rows):
    for (phase, label), count in STAGES:
        section = [row for row in rows if row["phase"] == phase]
        require(bool(section), f"missing {phase} phase")
        for j in range(count):
            fraction = j / (count - 1)
            yield label, section[round((len(section) - 1) * fraction)], fraction


def render(live=False):
    import mujoco as mj

    FRAMES.mkdir(parents=True, exist_ok=True)
    sources = []
    for key in KEYS:
        _result, rows, digest = inputs(key, live)
        sources.append(digest)
        sim = Twin(layouts()[key.split("-")[0]])
        m = sim.model
        m.vis.quality.shadowsize = 1024
        m.vis.quality.offsamples = 2
        cam = mj.MjvCamera()
        opt = mj.MjvOption()
        opt.flags[mj.mjtVisFlag.mjVIS_RANGEFINDER] = False
        with mj.Renderer(m, height=324, width=580) as renderer:
            for i, (_, row, fraction) in enumerate(samples(rows)):
                if fraction == 0:
                    print(key, row["phase"], i, flush=True)
                sim.data.qpos[:] = row["arm"]["qpos"]
                sim.data.mocap_pos[0] = row["cart"]
                mj.mj_forward(m, sim.data)
                pose(cam, row, fraction)
                if row["phase"] in dict(PICK):
                    cam.azimuth = 172 if key == "dusk-express" else 316
                    cam.elevation = -32
                    cam.distance += 0.11
                renderer.update_scene(sim.data, camera=cam, scene_option=opt)
                Image.fromarray(renderer.render()).save(
                    FRAMES / f"{key}-{i:04d}.png", compress_level=1
                )
    (FRAMES / "index.json").write_text(json.dumps(sources))


def frames():
    records = [inputs(k) for k in KEYS]
    require(
        json.loads((FRAMES / "index.json").read_text()) == [r[2] for r in records],
        "stale replay",
    )
    for i, pair in enumerate(zip(*(samples(r[1]) for r in records), strict=True)):
        img, _d, t = page(
            "自动调度    /    两次厨房配送",
            pair[0][0],
            "按动作阶段对齐回放。两侧独立计时，接触力由 MuJoCo 记录，时间轴经过压缩。",
        )
        for j, (_, row, _) in enumerate(pair):
            x = 48 + 604 * j
            skill = records[j][0]["team"]["dispatches"][0]["selected"]
            t(x, 204, LABELS[j], 22, TEXT, True)
            t(x + 580, 204, SKILLS[skill], 23, COLORS[skill], True, "rm")
            with Image.open(FRAMES / f"{KEYS[j]}-{i:04d}.png") as rgb:
                img.paste(rgb, (x, 230))
            a, b = [row["arm"]["contact_n"].get("pad_" + k, 0.0) for k in "ab"]
            t(x, 589, f"{row['time_s']:5.2f} s", 20, SOFT)
            t(x + 129, 589, f"杯高 {row['arm']['cup'][2] * 1000:.0f} mm", 20, SOFT)
            t(x + 580, 589, f"双指 {a:.1f} / {b:.1f} N", 20, COLORS[skill], False, "rm")
        yield i, pair[0][1]["phase"], img


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    render(parser.parse_args().live)

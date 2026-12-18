"""Reconstruct the full vision and navigation stack and rerun each neural pick."""

from __future__ import annotations

import argparse
import hashlib
import json
from zipfile import ZipFile

import numpy as np

from ..imitation.archive import pick_input, records
from ..imitation.report import checked_widths
from ..rgbd.audit import require
from ..team.audit import replay
from ..team.inputs import check_frame
from .manager import LETTERS, Manager, dispatch
from .scenes import MODES, ROOT, trials


def recheck(modes):
    import torch

    from ..imitation.learning import Picker
    from ..team.perception import Sensors

    torch.set_num_threads(1)
    sensor = Sensors()
    verified_frames = set()
    pickers = {k: Picker(k) for k in LETTERS if k in modes or "auto" in modes}
    manager = Manager()
    try:
        for mode in modes:
            nf = nr = ns = na = 0
            with ZipFile(ROOT / (mode + ".zip")) as z:
                for name in trials():
                    r, rows, plans = records(z, name)
                    journal = json.loads(z.read(name + "/world.json"))
                    gaps = checked_widths(r, rows, plans, mode)
                    replay(
                        r,
                        rows,
                        journal["facts"],
                        manager,
                        native=True,
                        predicted_gaps=gaps,
                    )
                    nr += len(r["routes"])
                    for i, frame in enumerate(r["perception"], 1):
                        # The paired arms see identical inputs. Reuse a check only when
                        # every image, pose, timestamp and output matches byte for byte.
                        key = f"{name}-{i}"
                        signature = (
                            hashlib.sha256(z.read(f"inputs/{key}.npz")).digest(),
                            json.dumps(
                                {k: v for k, v in frame.items() if k != "latency_ms"},
                                sort_keys=True,
                            ),
                        )
                        if signature not in verified_frames:
                            check_frame(z, key, frame, sensor)
                            verified_frames.add(signature)
                        nf += 1
                    t = r["team"]
                    for call, choice in zip(
                        t["inferences"], t["dispatches"], strict=True
                    ):
                        rgb, frame, q = pick_input(z, name, r, call)
                        result = dispatch(mode, manager, r["goal"], frame, rgb)
                        require(
                            result["selected"] == choice["selected"], "different skill"
                        )
                        if mode == "auto":
                            require(
                                result["content"] == choice["content"]
                                and result["dynamic_tokens"] == choice["dynamic_tokens"]
                                and all(
                                    abs(result["scores"][k] - choice["scores"][k])
                                    < 0.005
                                    for k in LETTERS
                                ),
                                "different Llama scores",
                            )
                            ns += 1
                        actual = pickers[result["selected"]].predict(rgb, frame, q)
                        require(
                            np.allclose(
                                actual, call["prediction"], rtol=1e-6, atol=1e-5
                            ),
                            "action replay",
                        )
                        na += 1
            print(
                mode,
                nf,
                "frames",
                nr,
                "routes",
                ns,
                "skill selections",
                na,
                "predictions",
                flush=True,
            )
        print("Distinct sensor checks", len(verified_frames), flush=True)
    finally:
        manager.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=[*MODES, "all"], default="all")
    arg = p.parse_args()
    recheck(MODES if arg.mode == "all" else (arg.mode,))

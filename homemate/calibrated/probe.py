"""Post-fit semantic robustness check with an unseen rewording. Never used in fit."""

from __future__ import annotations

import json
import math
from zipfile import ZipFile

from ..adaptive.manager import EXTRA_COST, INSTRUCTIONS, SemanticManager, adjusted
from ..dispatch.manager import select
from ..imitation.assets import sha
from ..rgbd.audit import require
from . import ROOT
from .archive import ARCHIVES
from .bank import difference, margin, score
from .fit import MODEL, fit, predict
from .router import Calibration
from .scenes import trials

PROBE = ROOT / "paraphrase.json"
WORDING = {
    "care": "Does this mug call for a careful grasp? Answer Yes for a fragile request or crowded view. Otherwise answer No.",
    "quick": "Is a fast grasp fine for this mug? Answer No for a fragile request or crowded view. Otherwise answer Yes.",
}


def inputs():
    with ZipFile(ARCHIVES["before"]) as z:
        return {
            name: d["content"]
            for name in trials()
            for d in json.loads(z.read(name + "/result.json"))["team"]["dispatches"]
        }


def compare(data, cal):
    prompts = inputs()
    require(
        data["model"] == sha(MODEL)
        and data["source"] == sha(ARCHIVES["before"])
        and data["wording"] == WORDING
        and set(data["entries"]) == set(prompts.values()),
        "probe binding",
    )
    # Same old pairs, same objective. Only change the response feature.
    rows = json.loads(MODEL.read_text())["rows"]
    direct_fit = fit(
        [{**r, "margin": difference(cal.bank[r["content"]]["care"])} for r in rows]
    )
    cuts = {
        "before": EXTRA_COST,
        "fit_only": direct_fit["cut"],
        "pair_only": EXTRA_COST,
        "after": cal.cut,
    }

    def selections(e):
        require(
            set(e) == set(WORDING)
            and all(
                set(p) == {"Yes", "No"} and all(math.isfinite(x) for x in p.values())
                for p in e.values()
            ),
            "probe scores",
        )
        return {
            "before": select(
                adjusted({"smolvla": difference(e["care"]), "diffusion": 0.0})
            ),
            "fit_only": predict(difference(e["care"]), cuts["fit_only"]),
            "pair_only": predict(margin(e), cuts["pair_only"]),
            "after": predict(margin(e), cal.cut),
        }

    changed = {k: [] for k in cuts}
    for name, s in prompts.items():
        a, b = selections(cal.bank[s]), selections(data["entries"][s])
        for method, names in changed.items():
            if a[method] != b[method]:
                names.append(name)
    return {
        "n": len(prompts),
        "unique": len(data["entries"]),
        "changed": changed,
        "thresholds": cuts,
    }


def run():
    entries = {s: {} for s in sorted(set(inputs().values()))}
    net = SemanticManager()
    try:
        for key, phrase in WORDING.items():
            net.instructions = INSTRUCTIONS.replace(
                INSTRUCTIONS.splitlines()[2].split("<|eot_id|>")[0], phrase
            )
            require(phrase in net.instructions, "invalid template")
            net.prefix = net._encode(net.instructions)
            for s, row in entries.items():
                row[key] = score(net, s)
            print(key, len(entries), flush=True)
    finally:
        net.close()
    data = {
        "source": sha(ARCHIVES["before"]),
        "model": sha(MODEL),
        "wording": WORDING,
        "entries": entries,
    }
    print(compare(data, Calibration()))
    PROBE.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    run()

"""Recompute eligibility, pairing, skill decisions, signed margins and service times."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
from functools import partial
from statistics import mean
from zipfile import ZipFile

import numpy as np

from ..adaptive.geometry import verify_dock
from ..adaptive.manager import adjusted, compact
from ..adaptive.profile import stats
from ..adaptive.report import check_new
from ..dispatch.manager import LETTERS, observe, select
from ..dispatch.report import row_for, summarize
from ..dispatch.scenes import trials as historical
from ..imitation.archive import records
from ..imitation.report import training
from ..rgbd.audit import require
from . import ROOT
from .archive import ARCHIVES
from .bank import difference, margin
from .fit import MODEL, calibration, predict
from .parallel import PROFILE
from .probe import PROBE
from .probe import compare as compare_paraphrase
from .router import Calibration, choose
from .scenes import trials
from .timing import matched, table, verify

LIVE = ROOT / "live" / "auto.zip"


def close_logits(a, b):
    return a.keys() == b.keys() and all(abs(a[k] - b[k]) < 0.005 for k in b)


def check_decision(mode, goal, rgb, frame, d, *, cal, variant):
    obs = observe(frame, rgb)
    content = compact(goal, obs)
    ref = cal.bank[content]
    if variant == "before":
        check_new(mode, goal, rgb, frame, d)
        require(
            close_logits(
                d["logits"],
                {"diffusion": ref["care"]["No"], "smolvla": ref["care"]["Yes"]},
            ),
            "live reference drift",
        )
        return
    entry = d["logits"]
    expected = choose(entry, cal.cut, tuple(LETTERS))
    require(
        mode == "auto"
        and d["content"] == content
        and d["evidence"] == obs
        and d["scan"] == frame["scan"]
        and d["candidates"] == list(LETTERS)
        and all(d[k] == v for k, v in expected.items())
        and 0 < d["route_ms"] < math.inf,
        "unbound calibrated decision",
    )
    if variant == "after":
        require(
            d["source"] == "compiled" and entry == ref, "unexpected compiled scores"
        )
    else:
        require(
            variant == "live"
            and d["source"] == "live"
            and entry.keys() == ref.keys()
            and all(close_logits(entry[k], ref[k]) for k in ref),
            "live pair drift",
        )


def group(variant, cal, seen):
    result = {}
    cases = trials()
    live = variant == "live"
    if live:
        cases = {name: x for name, x in cases.items() if name.startswith("dusk-")}
    verifier = partial(check_decision, cal=cal, variant=variant)
    with ZipFile(LIVE if live else ARCHIVES[variant]) as z:
        require(
            {n.split("/")[0] for n in z.namelist() if n.endswith("/result.json")}
            == set(cases),
            "missing scene",
        )
        for name, (case, intent) in cases.items():
            row, calls = row_for(
                z, "auto", name, case, intent, seen, verify_decision=verifier
            )
            r, trace, _ = records(z, name)
            require(
                r["team"]["check_reach"] and len(calls) <= 1, "unexpected pick boundary"
            )
            motion = verify_dock(r, trace)
            keys = r["team"]["dispatches"]
            key = keys[0]["content"] if keys else None
            pair = cal.bank[key] if key else None
            perception = sum(f["latency_ms"] for f in r["perception"])
            row.update(
                group=variant,
                perception_ms=round(perception, 4),
                docked=int(bool(motion)),
                advance_mm=motion.get("advance_mm"),
                source=keys[0].get("source", "single") if key else None,
                care_gap=round(difference(pair["care"]), 6) if pair else None,
                quick_gap=round(difference(pair["quick"]), 6) if pair else None,
                paired_margin=round(margin(pair), 7) if pair else None,
            )
            result[name] = row
    return result


def pair(a, b, original, source, cal):
    changed = []
    with ZipFile(original) as za, ZipFile(source) as zb:
        for name, y in b.items():
            x = a[name]
            require(
                x["observation_sha256"] == y["observation_sha256"]
                and all(
                    x[k] == y[k]
                    for k in (
                        "expected",
                        "first_stop",
                        "frames",
                        "action_calls",
                        "skill_prompt",
                        "advance_mm",
                    )
                ),
                "unmatched observations",
            )
            for i in range(1, x["frames"] + 1):
                k = f"inputs/{name}-{i}.npz"
                require(za.read(k) == zb.read(k), "different RGB-D input")
            ra, rb = (json.loads(z.read(name + "/result.json")) for z in (za, zb))
            for u, v in zip(
                ra["team"]["inferences"], rb["team"]["inferences"], strict=True
            ):
                require(
                    u["scan"] == v["scan"]
                    and np.allclose(u["joints"], v["joints"], rtol=0, atol=1e-8),
                    "joint input drift",
                )
                if x["selected"] == y["selected"]:
                    require(
                        np.allclose(
                            u["prediction"], v["prediction"], rtol=1e-6, atol=1e-5
                        ),
                        "unchanged skill drift",
                    )
                else:
                    changed.append(name)
                require(
                    y["selected"]
                    == predict(margin(cal.bank[y["skill_prompt"]]), cal.cut),
                    "prediction source",
                )
    return changed


def bias(cal, contents):
    # A stress test for response-token preference. Perturb both answers by
    # adding the same fixed offset to the Yes logit of the two questions.
    old_flips = new_flips = reverse = 0
    direct = quick = paired = calibrated = previous = 0
    swaps = 0
    for content in contents:
        e = cal.bank[content]
        a, b = map(difference, (e["care"], e["quick"]))
        direct += int(a > 0)
        quick += int(b > 0)
        paired += int(margin(e) > 0)
        swaps += int((a > 0) == (b > 0))
        choice = choose(e, cal.cut, tuple(LETTERS))["selected"]
        old = select(adjusted({"diffusion": 0.0, "smolvla": a}))
        previous += int(old == "smolvla")
        calibrated += int(choice == "smolvla")
        reverse += int(
            choose(e, cal.cut, tuple(reversed(LETTERS)))["selected"] != choice
        )
        for delta in (-1.0, 1.0):
            altered = {
                q: {"Yes": v["Yes"] + delta, "No": v["No"]} for q, v in e.items()
            }
            old_flips += int(
                select(adjusted({"diffusion": 0.0, "smolvla": a + delta})) != old
            )
            new_flips += int(
                choose(altered, cal.cut, tuple(LETTERS))["selected"] != choice
            )
    return {
        "n": len(contents),
        "unique": len(set(contents)),
        "care_yes": direct,
        "quick_yes": quick,
        "same_polarity": swaps,
        "positive_paired": paired,
        "previous_smolvla": previous,
        "new_smolvla": calibrated,
        "perturbations": 2 * len(contents),
        "before_flips": old_flips,
        "after_flips": new_flips,
        "registration_flips": reverse,
    }


def totals(rows):
    delivery = [r for r in rows if r["correct_delivery"]]
    result = summarize(rows)
    result["mean_wall_s"] = round(mean(r["wall_s"] for r in rows), 4)
    result["docked"] = sum(r["docked"] for r in rows)
    for k in ("express", "delicate"):
        sub = [r for r in delivery if r["request"] == k]
        result[k] = {
            "n": len(sub),
            "smolvla": sum(r["smolvla"] for r in sub),
            "mean_peak_n": round(mean(r["peak_pad_n"] for r in sub), 4)
            if sub
            else None,
            "mean_tilt_deg": round(mean(r["max_carry_tilt_deg"] for r in sub), 4)
            if sub
            else None,
        }
    result["active_inference_ms"] = stats(
        [
            r["selection_ms"] + r["perception_ms"] + (r["total_infer_ms"] or 0)
            for r in rows
        ]
    )
    return result


def closed_loop():
    reference = calibration()
    require(reference == json.loads(MODEL.read_text()), "fit is not reproducible")
    require(not set(trials()) & set(historical()), "overlap in scenarios")
    cal = Calibration()
    seen = training()
    seen.update(x["input_sha"] for x in reference["rows"])
    old, new, live = [group(k, cal, seen) for k in ("before", "after", "live")]
    changes = pair(old, new, ARCHIVES["before"], ARCHIVES["after"], cal)
    require(not pair(new, live, ARCHIVES["after"], LIVE, cal), "online decision drift")
    require(
        all(
            live[k]["selected"] == new[k]["selected"]
            and live[k]["status"] == new[k]["status"]
            for k in live
        ),
        "live outcome",
    )
    content = [r["skill_prompt"] for r in new.values() if r["selected"]]
    probes = compare_paraphrase(json.loads(PROBE.read_text()), cal)
    out = {
        "groups": {
            k: totals(list(g.values())) for k, g in (("before", old), ("after", new))
        },
        "paraphrase": probes,
        "changed_skills": changes,
        "changed_outcomes": [n for n in old if old[n]["status"] != new[n]["status"]],
        "decision_audit": bias(cal, content),
        "grammar_audit": bias(cal, list(cal.bank)),
        "live": [
            {
                "name": k,
                "result": x["status"],
                "selected": x["selected"],
                "route_ms": x["route_ms"],
            }
            for k, x in live.items()
        ],
    }
    csvfile = io.StringIO()
    writer = csv.DictWriter(
        csvfile, fieldnames=list(next(iter(old.values()))), lineterminator="\n"
    )
    writer.writeheader()
    for g in (old, new):
        writer.writerows(g.values())
    return out, csvfile.getvalue()


def report(write=False):
    data, rows = closed_loop()
    times = json.loads(PROFILE.read_text())
    data["parallel"] = verify(times)
    data["paired_latency"] = matched(times["waves"])
    for path, content in (
        ("trials.csv", rows),
        ("timing.csv", table(times["waves"])),
        ("summary.json", json.dumps(data, indent=2, allow_nan=False) + "\n"),
    ):
        if write:
            (ROOT / path).write_text(content)
        else:
            require((ROOT / path).read_text() == content, path)
    for k, r in data["groups"].items():
        print(
            k,
            r["pass_task"],
            "/",
            r["tasks"],
            "lifts",
            r["lifts"],
            "/",
            r["positive"],
            "E2E",
            data["parallel"][k]["e2e_ms"],
        )
    print(data["decision_audit"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    report(p.parse_args().write)

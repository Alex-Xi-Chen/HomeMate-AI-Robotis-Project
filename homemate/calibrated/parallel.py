"""Paired, bounded parallel service benchmark from in-memory RGB-D to a returned action.

One process owns each context. Each wave has two requests per process and a
shared arrival time. Sensor arrays are sent over real multiprocessing queues.
No worker receives a known decision, label, layout ID, or expected pose.
"""

from __future__ import annotations

import json
import multiprocessing as mp
import os
import random
import traceback
from itertools import permutations
from time import monotonic_ns
from types import SimpleNamespace
from zipfile import ZipFile

from ..ablation.archive import decode
from ..adaptive.manager import dispatch as original
from ..autonomy.scene import STATIONS
from ..cross.protocol import valid_observation
from ..dispatch.manager import LETTERS
from ..imitation.archive import records
from ..imitation.assets import sha
from ..imitation.motion import validated
from ..rgbd.audit import require
from ..team.agents import MAX_PICK_REACH_M, forward_reach, review_failure, review_need
from . import ROOT
from .archive import ARCHIVES
from .fit import MODEL
from .router import CalibratedManager, dispatch
from .scenes import trials

WORKERS = 3
BURST = WORKERS * 2
METHODS = ("before", "compiled", "after")
PROFILE = ROOT / "parallel.json"


def schedule():
    names = list(trials())
    orders = list(permutations(METHODS))
    require(len(names) % BURST == 0, "incomplete wave")
    for repeat in range(2):
        order = names.copy()
        random.Random(741 + repeat).shuffle(order)
        for i in range(0, len(order), BURST):
            methods = orders[i // BURST % len(orders)]
            if repeat:
                methods = methods[::-1]
            yield repeat, order[i : i + BURST], methods


def packet(z, name):
    data, trace, _ = records(z, name)
    views = []
    for j, f in enumerate(data["perception"], 1):
        rgb, depth, odom, _ = decode(z, f"{name}-{j}")
        views.append((rgb, depth, odom, f["stamp"], f["target"], f["view"], f["scan"]))
    joints = next(r["arm"]["qpos"][9:17] for r in trace if r["time_s"] == views[-1][3])
    first = data["events"][0]
    return data["goal"], first["context"], first["options"], views, joints


class CachedOriginal:
    """Ablation: identical single question and hand bias, only raw scores cached."""

    def __init__(self, calibration):
        self.calibration = calibration

    def score(self, content):
        v = self.calibration.bank[content]["care"]
        return {"diffusion": v["No"], "smolvla": v["Yes"]}, False, 0


def infer(net, models, sensors, method, payload):
    from ..rgbd.cloud import project

    goal, context, actions, views, joints = payload
    started = monotonic_ns()
    station, _ = net.choose(goal, context, actions)
    require(net.nav_hit, "navigation was not warmed")
    searched = monotonic_ns()
    previous = None
    evidence = []
    for rgb, depth, odom, stamp, target, camera, scan in views:
        state = SimpleNamespace(x=odom[0], y=odom[1], yaw=odom[2], time_s=stamp)
        sensors.camera = camera
        xyz, colors = project(rgb, depth)
        f = sensors.detect(rgb, xyz, colors, state, STATIONS[target][1])
        f.update(scan=scan, target=target)
        require(valid_observation(f), "invalid live observation")
        evidence.append({"scan": scan, "ok": f["ok"], "pose": f["pose"]})
        if camera == "front_rgb":
            previous = f["pose"]["xy"] if f["ok"] else None
    allow = f["ok"] and forward_reach(f) <= MAX_PICK_REACH_M
    if allow:
        allow = not (
            review_need(f) if f["view"] == "front_rgb" else review_failure(f, previous)
        )
    seen = monotonic_ns()
    choice = pred = None
    if allow:
        if method == "after":
            choice = dispatch("auto", net, goal, f, rgb)
        else:
            manager = net if method == "before" else CachedOriginal(net.calibration)
            choice = original("auto", manager, goal, f, rgb)
    routed = monotonic_ns()
    if choice:
        pred = models[choice["selected"]].predict(rgb, f, joints)
        validated(pred, f["pose"]["gap_mm"])
        pred = pred.tolist()
    return {
        "station": station,
        "observations": evidence,
        "choice": choice,
        "prediction": pred,
        "stamps": [started, searched, seen, routed, monotonic_ns()],
    }


def worker(index, requests, responses, warm):
    import torch

    from ..imitation.learning import Picker
    from ..team.perception import Sensors

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    net = None
    try:
        net = CalibratedManager()
        sensors = Sensors()
        models = {k: Picker(k) for k in LETTERS}
        # Warm both search goals, the original prefix and both action experts.
        for goal, context, actions, _, _ in warm:
            net.choose(goal, context, actions)
        first = warm[0]
        record = infer(net, models, sensors, "before", first)
        require(record["choice"] is not None, "no positive warmup")
        f = {**record["observations"][-1], "odom": first[3][-1][2]}
        for k, model in models.items():
            if k != record["choice"]["selected"]:
                model.predict(first[3][-1][0], f, first[4])
        responses.put((index, -1, None))
        while True:
            msg = requests.get()
            if msg is None:
                break
            i, method, payload = msg
            responses.put((index, i, infer(net, models, sensors, method, payload)))
    except Exception:  # noqa: BLE001 - relay worker errors with their traceback
        responses.put((index, -2, traceback.format_exc()))
    finally:
        if net:
            net.close()


def receive(q):
    index, i, record = q.get(timeout=300)
    now = monotonic_ns()
    if i == -2:
        raise RuntimeError(record)
    return index, i, record, now


def exercise(context, payloads, warm):
    responses = context.Queue()
    jobs = [context.Queue(maxsize=2) for _ in range(WORKERS)]
    processes = [
        context.Process(target=worker, args=(i, q, responses, warm))
        for i, q in enumerate(jobs)
    ]
    results = []
    try:
        for p in processes:
            p.start()
        require(
            {receive(responses)[:2] for _ in processes}
            == {(i, -1) for i in range(WORKERS)},
            "workers not ready",
        )
        for repeat, names, methods in schedule():
            for method in methods:
                t0 = monotonic_ns()
                for i, name in enumerate(names):
                    jobs[i % WORKERS].put((i, method, payloads[name]), timeout=60)
                samples = []
                for _ in names:
                    index, i, r, t1 = receive(responses)
                    samples.append(
                        {
                            "name": names[i],
                            "position": i,
                            "worker": index,
                            "received_ns": t1 - t0,
                            **{k: v for k, v in r.items() if k != "stamps"},
                            "stamps_ns": [s - t0 for s in r["stamps"]],
                        }
                    )
                print(
                    "WAVE",
                    repeat,
                    method,
                    names[0],
                    round((t1 - t0) / 1e9, 3),
                    flush=True,
                )
                results.append({"repeat": repeat, "method": method, "samples": samples})
        for q in jobs:
            q.put(None)
        for p in processes:
            p.join(timeout=90)
            require(p.exitcode == 0, "worker exit")
    finally:
        for p in processes:
            if p.is_alive():
                p.terminate()
                p.join(timeout=15)
    return results


def run():
    from .timing import summarize, verify

    # Decode and hash the archives outside the timer. No inference results are sent.
    with ZipFile(ARCHIVES["before"]) as z:
        payloads = {name: packet(z, name) for name in trials()}
    warm = [payloads[f"dusk-{k}"] for k in ("express", "delicate")]
    results = exercise(mp.get_context("spawn"), payloads, warm)
    data = {
        "workers": WORKERS,
        "threads": 1,
        "burst": BURST,
        "affinity": sorted(os.sched_getaffinity(0)),
        "source": sha(ARCHIVES["before"]),
        "model": sha(MODEL),
        "waves": results,
        "summary": summarize(results),
    }
    from . import OUT

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "last_profile.json").write_text(json.dumps(data, allow_nan=False))
    verify(data)
    PROFILE.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    print(data["summary"])


if __name__ == "__main__":
    run()

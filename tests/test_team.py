"""Multi-agent contracts, action denial and independent verification of all published records."""

from __future__ import annotations

import io
import json
import sqlite3
from threading import Lock
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import pytest

from homemate.autonomy.react import Task
from homemate.autonomy.scene import STATIONS
from homemate.team.agents import (
    graph,
    legal_extensions,
    navigation,
    reflection,
    review_need,
)
from homemate.team.audit import motion, replay
from homemate.team.memory import World
from homemate.team.probe import verify
from homemate.team.report import REPORT, calculate, score
from homemate.team.safety import MAX_FRAMES, Arbiter, check


def run_record(name, mode="D"):
    with ZipFile(REPORT / f"runs-{mode}.zip") as z:
        return json.loads(z.read(f"{name}/result.json"))


def test_archived_experiments_with_physics_and_journal():
    report, table = calculate()
    assert report == json.loads((REPORT / "summary.json").read_text())
    assert table == (REPORT / "trials.csv").read_text()
    assert report["cold"]["detours"] == report["cold"]["correct_delivery"] == 1
    assert report["cold"]["attempts"] == 2
    with ZipFile(REPORT / "probe.zip") as z:
        assert verify(z) == json.loads((REPORT / "probe.json").read_text())


def test_a_misdelivery_cannot_count_as_a_success():
    r = run_record("latch", "A")
    assert r["delivered"] and r["arm"]["placed"]
    assert score(r)["false_pick"] == 1 and score(r)["pass_task"] == 0
    assert score(run_record("latch"))["pass_task"] == 1
    assert score(run_record("warm", "A"))["pass_task"] == 0


def test_audit_rejects_stale_feedback_and_wrong_permission():
    with ZipFile(REPORT / "runs-A.zip") as z:
        r = json.loads(z.read("near/result.json"))
        rows = [json.loads(x) for x in z.read("near/trace.jsonl").splitlines()]
        plans = json.loads(z.read("near/plans.json"))["segments"]
    r["events"][2]["owner"] = "navigation"
    with pytest.raises(ValueError, match="unbound action"):
        replay(r, rows, None)
    rows[1]["h743"]["tick"] = rows[0]["h743"]["tick"]
    with pytest.raises(ValueError, match="stale SIL feedback"):
        motion(r, rows, plans)


def test_memory_isolated_by_goal_and_expires(tmp_path):
    path = tmp_path / "db.sqlite"
    first = World(path, "white mug")
    assert first.hint() is None
    first.record(
        1, "perception", "side", {"event": "seen", "stamp": 1, "pose": "discarded"}
    )
    assert first.recent("side") == ["seen"]
    assert (
        "discarded" not in first.db.execute("select evidence from facts").fetchone()[0]
    )
    with pytest.raises(sqlite3.IntegrityError):
        first.record(1, "navigation", "side", {"event": "forged"})
    first.finish("delivered", "side")
    first.close()
    for goal, hint in (("other", None), ("white mug", "side"), ("white mug", None)):
        journal = World(path, goal)
        assert journal.hint() == hint and not journal.recent("side")
        journal.finish("not_found", "kitchen")
        journal.close()


def test_journal_can_only_order_available_destinations():
    state = {
        "hints": [],
        "remembered": "kitchen",
        "options": {"visit_side": "S", "visit_kitchen": "K"},
    }
    assert navigation(state)["options"] == {"visit_kitchen": "K"}
    state["options"] = {"visit_side": "S"}
    assert navigation(state)["options"] == state["options"]
    state["options"] = {"inspect": "look"}
    assert not navigation(state)


def test_compiled_supervisor_graph_enforces_review():
    pytest.importorskip("langgraph.graph")
    frame = run_record("latch")["perception"][0]
    legal = {"grasp": "move", "inspect": "look"}
    state = {
        "hints": [],
        "frame": frame,
        "frames": 1,
        "recent": [],
        "remembered": None,
        "station": "side",
        "legal": legal,
        "options": legal,
    }

    def supervisor(s):
        assert len(s["options"]) == 1
        return {"tool": next(iter(s["options"]))}

    def safety(s):
        assert s["tool"] in legal_extensions(s, "D")
        return {}

    result = graph("D", supervisor, safety).invoke(state)
    assert result["tool"] == "change_view"
    assert result["hints"][-1]["reason"] == "short_protrusion"
    assert "grasp" not in legal_extensions(state, "D")
    state["frames"] = MAX_FRAMES
    assert graph("D", supervisor, safety).invoke(state)["tool"] == "decline"
    assert "change_view" not in legal_extensions(state, "D")


def test_second_view_requires_consistent_object_and_shape():
    front, second = run_record("warm")["perception"]
    assert review_need(front) == "uncertain_geometry_or_color"
    s = {
        "hints": [],
        "frame": second,
        "options": {},
        "legal": {"grasp": "move"},
        "anchor": None,
    }
    assert "grasp" in reflection(s)["options"]
    s["anchor"] = [0.0, 0.0]
    assert reflection(s)["hints"][-1]["reason"] == "different_object"
    assert "grasp" not in legal_extensions(s, "D")
    s["anchor"] = second["pose"]["xy"]
    second["shape_check"]["dark_ratio"] = 0.2
    assert "decline" in reflection(s)["options"]
    second["shape_check"]["dark_ratio"] = 1
    second["shape_check"]["protrusion_mm"] = None
    assert "grasp" not in legal_extensions(s, "D")


def test_reject_unlisted_model_action():
    bad = SimpleNamespace(choose=lambda *_: ("grasp", {}))
    with pytest.raises(ValueError, match="guard"):
        Task().choose(bad, {"visit_side": "S", "visit_kitchen": "K"})


def test_one_shot_permission_and_content_binding():
    gate = Arbiter.__new__(Arbiter)
    gate.proposal = "request"
    gate.received = None
    gate.approved = False
    gate.validate = lambda: "ok"
    gate.receive(SimpleNamespace(data="unmatched"))
    assert not gate.authorize(None, SimpleNamespace()).success
    gate.receive(SimpleNamespace(data="request"))
    assert gate.authorize(None, SimpleNamespace()).success
    gate.receive(SimpleNamespace(data="request"))
    assert not gate.authorize(None, SimpleNamespace()).success


def test_lock_replay_and_revocation():
    pytest.importorskip("std_srvs.srv")
    gate = Arbiter.__new__(Arbiter)
    gate.lock = Lock()
    gate.last = 0
    gate.approved = False
    gate.proposal = gate.received = None

    def wait(ready):
        assert ready()

    def submit(req):
        res = gate.authorize(req, SimpleNamespace())
        return SimpleNamespace(done=lambda: True, result=lambda: res)

    gate.base = SimpleNamespace(wait=wait)
    gate.pub = SimpleNamespace(publish=gate.receive)
    gate.client = SimpleNamespace(call_async=submit)
    with (
        gate.permit({"step": 1}, lambda: "ok"),
        pytest.raises(ValueError, match="actuator_busy"),
        gate.permit({"step": 2}, lambda: "ok"),
    ):
        pytest.fail("two executors")
    with (
        pytest.raises(ValueError, match="replayed_action"),
        gate.permit({"step": 1}, lambda: "ok"),
    ):
        pytest.fail("replay")
    it = iter(("ok", "h743_interlock"))
    with (
        pytest.raises(ValueError, match="permit_invalidated"),
        gate.permit({"step": 2}, lambda: next(it)),
    ):
        pytest.fail("stale grant")
    assert not gate.approved and not gate.lock.locked()


def test_freshness_pose_and_physical_guards():
    wrong_station, frame = run_record("near")["perception"]
    assert not wrong_station["ok"] and wrong_station["target"] == "kitchen"
    assert frame["ok"] and frame["target"] == "side"
    task = Task(at="side", target=frame["pose"])
    proposal = {
        "tool": "grasp",
        "owner": "manipulation",
        "stamp": frame["stamp"],
        "step": 3,
    }
    ready = (3, 8, 9, 0, 1, 0)

    def gate(status=ready, when=frame["stamp"], holding=False):
        return check(proposal, task, status, when, frame, 1, holding, {"grasp"})

    assert gate() == "ok"
    assert gate(when=0) == "stale_odometry"
    assert gate((3, 8, 9, 2, 1, 0)) == "h743_interlock"
    assert gate((3, 8, 9, 0, 3, 0)) == "h743_interlock"
    assert gate(holding=True) == "load_mismatch"
    task.missed = True
    assert gate() == "unsafe_recovery"
    task.missed = False
    task.attempts = 2
    assert gate() == "retry_limit"
    task.attempts = 0
    proposal["stamp"] += 1
    assert gate(when=proposal["stamp"]) == "stale_or_unverified_target"
    proposal["stamp"] = frame["stamp"]
    proposal["owner"] = "navigation"
    assert gate() == "illegal_skill"
    proposal["owner"] = "manipulation"
    frame["pose"]["gap_mm"] = 105
    next(c["pose"] for c in frame["instances"] if c["accepted"])["gap_mm"] = 105
    assert gate() == "unsafe_pose"
    frame["instances"] = []
    assert gate() == "stale_or_unverified_target"


def test_native_navfn_and_invalid_docks():
    pytest.importorskip("nav2_msgs.action")
    from homemate.team.navigation import cell, cost, pose
    from homemate.world.apartment import Apartment

    home = Apartment()
    start = (5, 3)
    dock = STATIONS["side"][0]
    assert cost(home, start, dock, []) > 0
    assert cost(home, start, start, []) == 0
    assert cost(home, start, dock, [dock]) < 0
    assert cost(home, start, dock, [(5, 2), (5, 4), (4, 3), (6, 3)]) < 0
    assert cost(home, (-1, 3), dock, []) < 0
    msg = pose(dock)
    assert cell(msg) == dock
    msg.header.frame_id = "other"
    with pytest.raises(ValueError):
        cell(msg)


def test_registered_side_camera_matches_render_geometry():
    mj = pytest.importorskip("mujoco")
    pytest.importorskip("open3d")
    from homemate.autonomy.scene import Twin
    from homemate.team.perception import ReviewPose
    from homemate.team.scenes import cases

    twin = Twin(cases()["short"], parked=True)
    xyz = np.array([[0.0, 0.0, 0.0], [0.1, -0.1, 0.4], [-0.12, 0.1, 0.6]])
    for yaw in (0.0, -0.7, -np.pi / 2, 2.1):
        twin.data.qpos[2] = 0.07
        twin.data.qpos[3:7] = [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]
        mj.mj_forward(twin.model, twin.data)
        camera = twin.data.cam("review_rgb")
        robot = SimpleNamespace(x=twin.data.qpos[0], y=twin.data.qpos[1], yaw=yaw)
        expected = (xyz * [1, -1, -1]) @ camera.xmat.reshape(3, 3).T + camera.xpos
        np.testing.assert_allclose(
            ReviewPose(robot).optical_to_world(xyz), expected, atol=1e-6
        )


def test_corrupt_archived_depth_fails():
    from homemate.team.inputs import check_frame

    with ZipFile(REPORT / "runs-D.zip") as z:
        raw = z.read("inputs/near-1.npz")
    with np.load(io.BytesIO(raw)) as f:
        data = dict(f)
    data["depth_delta"][44, 55] ^= 1
    buf = io.BytesIO()
    np.savez(buf, **data)
    source = SimpleNamespace(read=lambda _: buf.getvalue())
    with pytest.raises(ValueError, match="hash"):
        check_frame(source, "near-1", run_record("near")["perception"][0])

"""Narzędzia w Studio: zmiana profilu, ważność planu, zgodność z zadaniem i kreator."""

from dataclasses import replace
import json

import numpy as np
import pytest

from host.config import load_config
from host.config.fitting import equip
from host.config.tools import ADAPTIVE, JENGA, loads, matrix
from host.simulation.assembly import assembly

from .checker import CollisionChecker
from .planner import Planner, curve, schedule

pytest.importorskip("PySide6.QtWidgets")
from .motion import Compute, Setup
from .tool_ui import Profiles, Wizard, export

CFG = load_config()
SIDE = replace(JENGA, revision=2, tcp=matrix((180.0, 1.0, 0.0)))


def test_adaptive_moves_but_does_not_pick():
    planner = Planner(equip(CFG, ADAPTIVE), tooling=True, slack=5)
    rows = planner.path(curve([160, -40, 60], [160, 40, 60], count=6))
    plan = schedule(planner, rows)
    assert plan.tool == ADAPTIVE.fingerprint
    assert plan.xyz[-1] == pytest.approx([160, 40, 60], abs=1e-6)
    with pytest.raises(ValueError, match="Adaptacyjny"):
        planner.pick([150, -60, 2], [150, 60, 2])


def test_checker_uses_own_tool_geometry():
    # Przeszkoda leży w stopce chwytaka adaptacyjnego, czyli w wolnym miejscu między szczękami Jengi.
    q = [90, 90, 90, 90, 90, 171]
    center = assembly(q, equip(CFG, ADAPTIVE))[0].bounds["stopka_A"][0]
    box = center, np.eye(3), np.full(3, 2.0)
    assert CollisionChecker(CFG, [box]).pose(q) is None
    found = CollisionChecker(equip(CFG, ADAPTIVE), [box]).pose(q)
    assert found is not None and found[1] == "Obiekt 1"


@pytest.mark.parametrize("tool", [JENGA, ADAPTIVE], ids=["jenga", "adaptacyjny"])
def test_travel_bounds_real_motion(tool):
    cfg = equip(CFG, tool)
    checker = CollisionChecker(cfg)
    rng = np.random.default_rng(4)
    low, high = np.array(cfg.joint_limits, float).T
    for _ in range(25):
        a = rng.uniform(low, high)
        b = np.clip(a + rng.uniform(-3, 3, 6), low, high)
        first, second = (assembly(q, cfg)[0] for q in (a, b))
        moved = max(float(np.linalg.norm(first[n] - second[n], axis=2).max()) for n in first if n != "zebatka")
        assert moved <= checker.travel(a, b) + 1e-3


def planned(w):
    options = dict(kind="line", start=[160, -40, 60], end=[160, 40, 60], control=None, margin=5, weight=0.5)
    job = Compute(w.cfg, options, [])
    job.run()
    assert not job.error
    return job


def test_tool_change_invalidates_plan_and_rows(window):
    w = window
    job = planned(w)
    w.motion.show(job)
    assert w.motion.trajectory is not None
    w.edit_rows([w.q.copy(), [100, 80, 105, 90, 90, 90]])
    w.tooling.use(ADAPTIVE)
    assert w.motion.trajectory is None and not w.motion.replay.isEnabled()
    assert w.tooling.stale and w.tooling.approve.isEnabled()
    with pytest.raises(ValueError, match="innego narzędzia"):
        w.motion.show(job)
    with pytest.raises(ValueError, match="innego narzędzia"):
        w.play_rows()
    w.console.clips["Ruch 1"] = [w.q.copy()]
    w.console.run([["Pozycja", "90,80,100,90,90,90"]])
    assert "innego narzędzia" in w.console.status.text()
    w.tooling.accept()
    w.play_rows()
    assert w.timer.isActive()
    w.stop()


def test_empty_project_takes_new_tool(window):
    window.tooling.use(ADAPTIVE)
    assert not window.tooling.stale
    window.edit_rows([window.q.copy()])
    assert not window.tooling.stale
    window.view.render_pose()


def test_project_keeps_tool(window, tmp_path):
    w = window
    assert "tool" not in json.loads(w.snapshot())
    w.edit_rows([w.q.copy()])
    w.tooling.use(SIDE)
    path = str(tmp_path / "a.robotarm")
    w.write(path)
    w.projects.new()
    assert w.cfg.tool == JENGA and not w.tooling.stale
    w.load(path)
    assert w.cfg.tool == SIDE and w.tooling.stale and w.gesture_cfg.tool == SIDE
    data = json.loads(w.snapshot())
    data["tool"]["profile"]["stl"]["zebatka"] = "0" * 64
    bad = tmp_path / "b.robotarm"
    bad.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="zebatka"):
        w.load(str(bad))


def test_incompatible_tasks_are_blocked(window):
    from .bench import launch
    from .festival import launch_show
    from .jenga_ui import launch_tower

    window.tooling.use(ADAPTIVE)
    for start in (launch, launch_show, launch_tower):
        with pytest.raises(ValueError, match="Adaptacyjny"):
            start(window)
    dialog = Setup(window, 0)
    dialog.launch()
    assert "klocka Jenga" in dialog.hint.text() and dialog.job is None
    dialog.deleteLater()


def test_profiles_window(window, tmp_path):
    dialog = Profiles(window)
    dialog.add(SIDE)
    assert dialog.selected == SIDE
    dialog.use()
    assert window.cfg.tool == SIDE and dialog.status.text() == "Aktywne"
    with pytest.raises(ValueError, match="Zwiększ"):
        dialog.add(replace(SIDE, tcp=matrix((181.0, 1.0, 0.0))))
    dialog.deleteLater()


def test_wizard_and_export(window, tmp_path):
    from host.simulation import tcp

    # Pozy z obliczonej IK, więc wynik musi zgadzać się z profilem SIDE.
    from host.simulation.target import target_plan

    cfg = equip(CFG, SIDE)
    poses = [
        target_plan(cfg, [90, 90, 90, 90, roll, 90], [270, 30, 120], pitch)[-1][1:]
        for roll, pitch in [(0, -80), (60, -35), (120, -60), (180, -45), (30, -70), (150, -35), (90, -80)]
    ]
    w = Wizard(window)
    w.show()
    w.next()
    w.next()
    assert w.currentPage() is w.poses and "co najmniej" in w.poses.status.text()
    for q in poses:
        w.poses.add(q)
    w.next()
    assert w.currentPage() is w.outcome, w.poses.status.text()
    assert w.result_tool.offset == pytest.approx(SIDE.offset, abs=0.01)
    assert "poz" in w.outcome.text.text()
    with pytest.raises(ValueError, match="kreator"):
        window.tooling.use(ADAPTIVE)
    for kind in ("json", "csv", "pdf"):
        export(tmp_path / f"wynik.{kind}", w.result_tool, w.fit)
    assert loads((tmp_path / "wynik.json").read_text(encoding="utf-8")) == w.result_tool
    assert (tmp_path / "wynik.csv").read_text(encoding="utf-8-sig").count("błąd pozy") == len(poses)
    assert (tmp_path / "wynik.pdf").read_bytes().startswith(b"%PDF")
    assert len(tcp.rows(w.result_tool)) > 15
    w.outcome.use.setChecked(True)
    w.accept()
    assert window.cfg.tool == w.result_tool
    w.deleteLater()

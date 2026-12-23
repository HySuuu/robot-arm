"""Okna fizyki, planowania, stanowiska, statyki, dynamiki i wieży."""

import pytest

pytest.importorskip("PySide6.QtWidgets")
from .results import motion, tower


def test_physics_report(window):
    pytest.importorskip("pybullet")
    import json

    from .lab import Lab, Run

    d = Lab(window)
    d.mode.setCurrentIndex(1)
    d.job = Run(1, dict(acceleration=4), window.cfg)
    d.job.run()
    assert not d.job.error
    d.complete()
    d.slider.setValue(12)
    assert len(d.job.frames) == 24 and not d.preview.pixmap().isNull()
    data = json.loads(d.report())
    assert data["wyniki"]["kontakt"] and data["przebieg"][-1][0] == 1
    assert d.graph.pixmap().width() == 480
    d.close()


def test_motion_map(window):
    import numpy as np

    from .motion import Compute

    pytest.importorskip("moderngl")
    job = Compute(window.cfg, dict(kind="map", margin=5), [])
    job.result = motion("map", np.array([[150.0, 50.0, 140.0, 6.0, 1.0], [230.0, 10.0, 160.0, 12.0, 0.0]]))
    window.draw()
    assert window.cad.active
    window.motion.show(job)
    window.draw()
    assert window.cad.r.points == 2
    assert window.motion.table()[1].shape == (2, 5)
    window.motion.clear()
    window.draw()
    assert window.cad.r.points == 0


def test_plan_preview(window):
    from .motion import Compute

    job = Compute(
        window.cfg,
        dict(kind="line", margin=5, weight=0.5, start=[235, -85, 2], end=[235, 85, 2], control=[275, 0, 42]),
        [],
    )
    job.run()
    assert not job.error
    window.motion.show(job)
    window.stop()
    window.draw()
    header, data = window.motion.table()
    assert len(header.split(";")) == data.shape[1]
    assert data[-1, 0] == pytest.approx(job.result.data.duration)
    assert not window.rows
    window.cad.cpu.setChecked(True)
    window.view.render_pose()
    assert window.view.frame.width() == 860


def test_physics_report_suite(window):
    import json

    pytest.importorskip("pybullet")
    from .lab import Lab, Run

    d = Lab(window)
    q = [*window.q[:5], 45]
    for index, args in [
        (0, dict(q=q, backlash_deg=1, delay_ms=25)),
        (3, dict(q=q, target=[105, *q[1:]], seconds=0.6)),
        (4, dict(force=0, levels=3)),
    ]:
        d.mode.setCurrentIndex(index)
        d.job = Run(index, args, window.cfg)
        d.job.run()
        assert not d.job.error
        d.complete()
        report = json.loads(d.report())
        assert len(report["przebieg"]) == len(d.job.frames) > 0
        assert report["wyniki"]
    d.close()


def test_bench_offline(window, tmp_path, monkeypatch):
    from host.config import load_config

    from .bench import Bench, QFileDialog, QMessageBox

    d = Bench(window)
    assert d.session.port is None and not d.plus.isEnabled()
    d.fields[0].setValue(91)
    d.channel.setCurrentIndex(1)
    d.fields[0].setValue(76)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_: str(tmp_path))
    monkeypatch.setattr(QMessageBox, "information", lambda *_: None)
    d.save_calibration()
    folder = next(tmp_path.glob("kalibracja-*"))
    assert load_config(folder / "config.yaml").rest_angles[:2] == [91, 76]
    assert (folder / "config.h").exists() and window.cfg.rest_angles[:2] == [90, 75]
    assert not any(d.report()["deklaracje"].values())
    d.close()


def test_public_show(window):
    from .festival import Festival
    from .vision import demo, identify

    before = window.snapshot()
    d = Festival(window)
    items, _ = identify(*demo(), False)
    row = (window.cfg.rest_angles, 1, items, 1)
    d.cache[0] = ([row, row], [1, 2])
    d.start(0)
    assert d.screen.original and d.timer.isActive()
    d.toggle()
    assert not d.timer.isActive()
    d.toggle()
    d.origin -= 5
    d.tick()
    assert d.count == 1 and d.delay.isActive()
    d.loop.setChecked(False)
    d.advance()
    assert d.worker is None
    d.failed("test")
    assert not d.cache
    d.reject()
    assert not d.delay.isActive() and before == window.snapshot()


def test_balance_window(window, app, tmp_path, monkeypatch):
    import json
    from time import monotonic, sleep

    from .balance_ui import Balance, QFileDialog

    d = Balance(window)
    d.compute()
    deadline = monotonic() + 45
    try:
        while d.worker and monotonic() < deadline:
            sleep(0.02)
            app.processEvents()
        assert len(d.rows) == 435, d.status.text()
        assert any(row["state"] == "w zakresie" for row in d.rows)
        d.inspect(6, 14)
        assert "X 200" in d.text.text()
        path = tmp_path / "report.json"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
        d.export()
        assert len(json.loads(path.read_text(encoding="utf8"))["grid"]) == 435
        d.fields[0].setValue(0)
        assert not d.rows and not d.table.item(6, 14)
    finally:
        d.reject()


def test_dynamic_panel(window, app, monkeypatch, tmp_path):
    from time import monotonic, sleep

    from .dynamics_ui import Dynamics, QFileDialog

    d = Dynamics(window)
    assert not d.controls[0].isEnabled()
    d.reject()
    window.edit_rows([[140, *window.q[1:]], window.q.copy()])
    before = window.snapshot()
    d = Dynamics(window)
    d.show()
    d.inputs[1].setValue(0.5)
    d.compute()
    end = monotonic() + 10
    try:
        while d.job and monotonic() < end:
            sleep(0.01)
            app.processEvents()
        assert d.result is not None, d.head.text()
        d.toggle()
        assert d.scale > 1
        d.slider.setValue(0)
        assert not d.grab().isNull()
        path = tmp_path / "dynamics.csv"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
        d.save()
        assert "inertia_kgf_cm_0" in path.read_text()
        d.inputs[0].setValue(50)
        assert d.result is None and not d.controls[3].isEnabled()
        assert window.snapshot() == before
    finally:
        d.reject()


def test_jenga_panel(window, app, monkeypatch, tmp_path):
    import json
    from time import monotonic, sleep

    from .jenga_ui import QFileDialog, Tower

    before = window.snapshot()
    d = Tower(window)
    d.inputs[0].setValue(1)
    d.show()
    d.compute()
    end = monotonic() + 30
    try:
        while d.job and monotonic() < end:
            sleep(0.02)
            app.processEvents()
        assert d.report and d.report["completed"] == 1, d.status.text()
        assert d.screen.original
        d.toggle()
        assert d.timer.isActive() and d.slider.value() == 0
        d.pause()
        d.jump(0)
        path = tmp_path / "tower.json"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
        d.export()
        assert json.loads(path.read_text(encoding="utf8"))["completed"] == 1
        d.inputs[3].setValue(0)
        assert not d.frames and not d.play.isEnabled()
        assert window.snapshot() == before
    finally:
        d.reject()


def test_planning_time_limit():
    from time import monotonic

    from .tasks import Worker

    def endless(cancel):
        while not cancel():
            pass
        raise InterruptedError("Anulowano")

    w = Worker(endless)
    w.deadline = monotonic() + 0.05
    w.run()
    assert "Przekroczono czas" in w.error and w.result is None


def test_partial_plan_is_not_played_as_full(window, monkeypatch):
    from .jenga_ui import QMessageBox, Tower
    from .scattered import plan_scattered
    from .test_scattered import scene

    trials, r = plan_scattered(window.cfg, scene()[:2], budget=1)
    assert (r["status"], r["missing"], len(r["unplaced"])) == ("częściowy", 1, 1)
    d = Tower(window)
    asked = []
    answers = iter([QMessageBox.No, QMessageBox.Yes])
    monkeypatch.setattr(QMessageBox, "question", lambda *a: asked.append(a[2]) or next(answers))
    try:
        d.preview(tower(trials, r))
        assert "PLAN CZĘŚCIOWY • brakuje 1 z 2" in d.status.text() and d.play.text() == "Odtwórz część planu"
        d.toggle()
        assert not d.timer.isActive()
        d.toggle()
        assert d.timer.isActive() and len(asked) == 2
        d.toggle()
        d.toggle()
        assert d.timer.isActive() and len(asked) == 2  # zgoda dotyczy całego planu
    finally:
        d.reject()


def test_resume_preview(window):
    from .jenga_ui import Tower
    from .scattered import plan_scattered
    from .test_scattered import scene

    trials, r = plan_scattered(window.cfg, scene()[:1], resume="1 2 3 4 5 6 7 9", camera=(140, 0, 800))
    assert r["completed"] == 9 and r["planned"] == 1 and trials[0].position == 7
    d = Tower(window)
    try:
        d.preview(tower(trials, r))
        assert len(d.frames[0][3]) == 8 and "8" in d.status.text()
    finally:
        d.reject()

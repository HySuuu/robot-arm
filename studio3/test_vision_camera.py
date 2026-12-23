"""Okno wizji z kamerą: utrata, uśpienie, zamrożenie i opóźnienie."""

import pytest

pytest.importorskip("PySide6.QtWidgets")

from .fakes import FakeCapture, finished, until
from .results import tower


def test_camera_feed(window, monkeypatch):
    from time import sleep

    from . import source, vision_ui
    from .vision import demo

    frame, _ = demo()

    class Camera:
        released = False

        def read(self):
            sleep(0.005)
            return True, frame

        def release(self):
            self.released = True

    capture = Camera()
    monkeypatch.setattr(source, "_open_camera", lambda *_: capture)
    d = vision_ui.Vision(window)
    d.toggle()
    try:
        for _ in range(100):
            if d.camera.latest is not None:
                break
            sleep(0.005)
        d.session.poll()
        assert d.setting
        for x, y in [(0, 0), (480, 0), (480, 600), (0, 600)]:
            d.corner(x, y)
        assert len(d.tracks) == 3
        d.toggle()
        assert capture.released
    finally:
        d.close()


@pytest.fixture
def feed(window, monkeypatch):
    """Okno Wizja z kolejnymi kamerami zwracanymi przy każdym otwarciu."""
    from . import source, vision_ui

    opened = []

    def start(*captures):
        queue = list(captures)

        def open_next(*_):
            cap = queue.pop(0) if len(queue) > 1 else queue[0]
            opened.append(cap)
            return cap

        monkeypatch.setattr(source, "_open_camera", open_next)
        monkeypatch.setattr(source, "RETRY_S", 0.005)
        d.toggle()
        d.timer.stop()
        return d

    d = vision_ui.Vision(window)
    d.opened = opened
    yield start
    d.done(0)  # close() nieotwartego okna nie zatrzymuje kamery


def test_camera_returns_after_sleep(feed):
    from .vision import demo

    frame, _ = demo()
    d = feed(FakeCapture(frame, fail_after=5), FakeCapture(frame))
    until(lambda: d.camera.latest)
    d.session.poll()
    before = d.origin
    d.camera_xyz, d.height_for = (0, 0, 900), before.device
    until(lambda: d.camera.session == 1)
    d.session.poll()
    assert len(d.opened) == 2 and d.opened[0].released
    assert d.origin.session != before.session and d.camera_xyz is None and d.session.base_used is None


def test_missing_camera_reports_at_once(feed):
    from .vision import demo

    d = feed(FakeCapture(demo()[0], fail_after=0))
    until(lambda: d.camera.error)
    d.session.poll()
    assert d.camera is None and "Brak obrazu" in d.info.text()


def test_lost_camera_gives_up(feed, monkeypatch):
    from . import source
    from .vision import demo

    monkeypatch.setattr(source, "RECOVER_S", 0.05)
    d = feed(FakeCapture(demo()[0], fail_after=4), FakeCapture(demo()[0], fail_after=0))
    until(lambda: d.camera.error)
    d.session.poll()
    assert d.camera is None and d.raw is None


def test_frozen_camera_blocks_planning(feed, monkeypatch):
    from .vision import demo

    frame, _ = demo()
    d = feed(FakeCapture(frame, still=True))
    until(lambda: d.camera.latest)
    d.session.poll()
    for x, y in [(0, 0), (480, 0), (480, 600), (0, 600)]:
        d.corner(x, y)
    assert d.tracks
    until(lambda: d.camera.frozen)
    d.session.poll()
    assert not d.tracks and "Zamrożony obraz" in d.monitor.text()


def test_unplug_during_lens_calibration(feed, monkeypatch):
    from . import source
    from .vision import Profile, demo

    monkeypatch.setattr(source, "RECOVER_S", 0.02)
    frame, _ = demo()
    d = feed(FakeCapture(frame, fail_after=6), FakeCapture(frame, fail_after=0))
    until(lambda: d.camera.latest)
    d.session.poll()
    result = Profile(frame.shape[1::-1], [])
    d.session.lens_job = True
    d.session.worker = finished((result, 0.2), frame=d.stamp)
    until(lambda: d.camera.error)
    d.session.complete()
    assert d.camera is None and d.raw is None and d.profile is not result
    assert "Wynik odrzucony" in d.info.text() and d.session.worker is None


def test_reconnect_rejects_running_jobs(feed):

    from .vision import Profile, demo

    frame, _ = demo()
    d = feed(FakeCapture(frame, fail_after=5), FakeCapture(frame))
    until(lambda: d.camera.latest)
    d.session.poll()
    frame_before = d.stamp
    until(lambda: d.camera.session == 1)
    lens = Profile(frame.shape[1::-1], [])
    d.session.lens_job, d.session.worker = True, finished((lens, 0.2), frame=frame_before)
    d.session.complete()
    assert d.profile is not lens and "Wynik odrzucony" in d.info.text()
    d.session.lens_job, d.session.plan_mode = False, "tower"
    d.session.worker = finished(tower([], dict(count=1, completed=1)), frame=frame_before)
    d.session.complete()
    assert "Plan odrzucony" in d.info.text() and d.tower_result is None


def test_latency_is_recorded_once_per_painted_frame(feed, app, monkeypatch, tmp_path):
    from .latency import load
    from .vision import demo
    from .vision_ui import QFileDialog

    d = feed(FakeCapture(demo()[0]))
    d.show()
    for _ in range(4):
        old = d.stamp
        until(lambda old=old: d.camera.latest and d.camera.latest[0] != old)
        d.session.poll()
        d.board.repaint()
        app.processEvents()
        d.board.repaint()  # samo odświeżenie okna nie dodaje próbki
    assert d.latency.report()["n"] == 4
    d.toggle()
    assert d.latency_btn.isEnabled()
    path = tmp_path / "o.csv"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
    d.save_latency()
    assert load(path).report()["n"] == 4 and "p95" in d.monitor.text()


def test_stuck_driver_does_not_block_window(window, monkeypatch):
    from threading import Event

    from . import source, vision_ui
    from .vision import demo

    gate, inside = Event(), Event()

    class Stuck(FakeCapture):
        def read(self):
            inside.set()
            gate.wait(5)
            return False, None

    monkeypatch.setattr(source, "STOP_S", 0.03)
    monkeypatch.setattr(source, "_open_camera", lambda *_: Stuck(demo()[0]))
    d = vision_ui.Vision(window)
    d.toggle()
    assert inside.wait(3)
    camera = d.camera
    d.toggle()
    assert d.camera is None and camera._thread.is_alive()
    gate.set()
    camera._thread.join(3)
    assert not camera._thread.is_alive()
    d.close()

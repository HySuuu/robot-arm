"""Okno wizji: plan, wznowienie i pomiar podstawy."""

import pytest

pytest.importorskip("PySide6.QtWidgets")

from .fakes import finished, still
from .results import sorting, tower

PLAN = tower([], dict(count=9, completed=9, alignment=None, initial=[]))


def test_vision_dialog(window):
    from .vision_ui import Vision, transfer

    d = Vision(window)
    d.example()
    assert d.table.rowCount() == 3
    d.reset()
    for xy in ((0, 0), (480, 0), (480, 600), (0, 600)):
        d.corner(*xy)
    assert d.scene.isEnabled()
    d.finish(None)
    transfer(window, d.selected, None)
    assert len(window.objects) == 3 and window.objects[0].color == "niebieski"
    window.draw()
    d.close()


def test_sort_interrupt(window):
    from .vision import demo, identify
    from .vision_ui import transfer

    items, _ = identify(*demo(), False)
    batch = [(window.q, 0.1, items, 1)]
    transfer(window, items, [batch])
    assert window.motion.payload is not None
    window.stop()
    assert window.motion.payload is None and window.objects == items


def test_platform(window):
    from .vision_ui import Vision

    d = Vision(window)
    d.platform_demo()
    assert d.auto_map and len(d.tracks) == 3
    d.raw[:90] = 0
    d.session.analyze()
    assert not d.scene.isEnabled() and not d.tracks and not d.profile.corners
    d.platform_demo()
    assert d.scene.isEnabled()
    d.close()


def test_replan_from_latest_frame(window, monkeypatch):
    from time import monotonic

    import cv2

    from .vision_ui import Vision
    from .watch import board_demo

    d = Vision(window)
    d.platform_demo()
    d.session.reference = list(d.tracks)
    image = board_demo()
    image[900:960, 660:720] = 225
    cv2.rectangle(image, (682, 904), (734, 956), (53, 65, 225), -1)
    d.camera = still(image)
    d.stamp = 0
    d.session.worker = finished(sorting([], False))
    d.session.lens_job = False
    calls = []
    monkeypatch.setattr(d.session, "plan", lambda: calls.append(d.replans))
    try:
        d.session.complete()
        assert calls == [1] and d.batch is None
        d.camera.latest = (monotonic(), image.copy())
        d.camera.latest[1][:95] = 0
        d.session.worker = finished(sorting([], False))
        d.session.complete()
        assert d.batch is None and not d.tracks
    finally:
        d.camera = None
        d.close()


def test_tower_camera_changed(window, monkeypatch):
    from time import monotonic

    import cv2

    from .vision_ui import Vision

    d = Vision(window)
    d.mode.setCurrentIndex(1)
    d.platform_demo()
    assert len(d.tracks) == 9 and d.shape.isEnabled() and not d.sort.isEnabled()
    d.session.plan_mode = "tower"
    d.session.reference = list(d.tracks)
    image = d.raw.copy()
    image[1125:1195, 200:360] = 27
    cv2.rectangle(image, (225, 1135), (375, 1185), (136, 196, 234), -1)
    d.stamp = 0
    d.camera = still(image)
    d.session.worker = finished(PLAN)
    d.session.lens_job = False
    calls = []
    monkeypatch.setattr(d.session, "plan", lambda: calls.append(d.replans))
    try:
        d.session.complete()
        assert calls == [1] and d.tower_result is None
        image[:100] = 0
        d.camera.latest = (monotonic(), image)
        d.session.worker = finished(PLAN)
        d.session.complete()
        assert d.tower_result is None and not d.tracks
    finally:
        d.camera = None
        d.close()


@pytest.fixture
def tower_plan(window, monkeypatch):
    """Okno z gotowym planem wieży i kamerą podstawianą przez test."""
    from time import monotonic

    from .vision_ui import Vision

    d = Vision(window)
    d.mode.setCurrentIndex(1)
    d.platform_demo()
    d.session.plan_mode, d.stamp = "tower", 0
    d.camera = still()
    d.session.remember()
    d.planned = []
    monkeypatch.setattr(d.session, "plan", lambda: d.planned.append([k for k, _ in d.session.reference]))

    def finish(image, result=None):
        d.camera.latest = (monotonic(), image)
        d.session.worker = finished(tower([], result) if result else PLAN, frame=d.stamp)
        d.session.complete()

    d.finish_plan = finish
    yield d
    d.camera = None
    d.close()


def test_hidden_block_is_not_replanned_without_it(tower_plan, monkeypatch, tmp_path):
    import json

    import cv2

    from .vision_ui import QFileDialog

    d = tower_plan
    hand = d.raw.copy()
    cv2.circle(hand, (660, 740), 62, (120, 140, 190), -1)
    d.finish_plan(hand)
    assert not d.planned and d.tower_result is None
    assert "niewidoczny" in d.info.text() and d.change_btn.isEnabled()
    path = tmp_path / "zmiana.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
    d.save_change()
    data = json.loads(path.read_text(encoding="utf-8"))
    hidden = [c for c in data["changes"] if c["change"] == "niewidoczny"]
    assert len(hidden) == 1 and data["blocked"] and len(data["before"]) == 9 and data["time"]


def test_removed_block_gives_new_plan_from_new_frame(tower_plan):
    d = tower_plan
    gone = next(k for k, o in d.tracks if abs(o.x - 250) < 2 and abs(o.y + 5) < 2)
    image = d.raw.copy()
    image[655:825, 620:700] = 27
    d.finish_plan(image)
    assert len(d.planned) == 1 and gone not in d.planned[0] and len(d.planned[0]) == 8
    assert d.session.reference_stamp == d.stamp and (d.session.reference_mat == d.mat).all()
    assert d.tower_result is None


def test_plan_needs_newer_frame(tower_plan):
    """Ta sama klatka po obliczeniach nie potwierdza planu ani nie tworzy nowego."""
    d = tower_plan
    d.finish_plan(d.raw.copy())
    assert d.tower_result is not None and not d.planned  # świeża klatka bez zmian


def test_plan_rejects_repeated_or_old_frame(tower_plan):
    from time import monotonic

    d = tower_plan
    for age in (0, 5):
        d.stamp = monotonic() - age
        d.camera.latest = (d.stamp, d.raw)
        d.session.worker = finished(PLAN, frame=d.stamp)
        d.session.complete()
        assert d.tower_result is None and not d.planned and "Plan odrzucony" in d.info.text()


def test_new_track_numbers_keep_resumed_plan(tower_plan, monkeypatch):
    from .test_alignment import point

    d = tower_plan
    loose = [d.tracks[0]]
    base = point(0)
    d.tracks = [*loose, base]
    d.session.remember()
    d.session.resume_fields = "auto"
    from .resume import inspect_tower

    _, initial, model = inspect_tower(d.tracks, "auto", None)
    monkeypatch.setattr(d.session, "poll", lambda: setattr(d, "stamp", d.camera.latest[0]))
    d.tracks = [(41, loose[0][1]), (42, base[1])]
    d.finish_plan(d.raw, dict(PLAN.report, alignment=model, initial=initial))
    assert d.tower_result is not None, d.info.text()


def test_jenga_evidence(window, monkeypatch):
    from time import monotonic

    import cv2

    from host.simulation.tower import slot

    from .vision_ui import QInputDialog, Vision

    d = Vision(window)
    d.mode.setCurrentIndex(1)
    d.platform_demo()
    d.camera = still()
    stamp = monotonic() - 0.5
    d.stamp = stamp
    monkeypatch.setattr(QInputDialog, "getItem", lambda *_: ("1", True))
    monkeypatch.setattr(QInputDialog, "getInt", lambda *_: (2, True))

    def frame(image):
        nonlocal stamp
        stamp += 0.05
        d.camera.latest = (stamp, image)
        d.session.poll()

    try:
        d.observe()
        raw = d.raw.copy()
        for _ in range(3):
            frame(raw)
        assert d.recover.isEnabled()
        calls = []
        monkeypatch.setattr(d.session, "plan", lambda: calls.append(d.session.defer))
        d.recovery()
        assert calls == [1]
        hidden = raw.copy()
        hidden[250:800, 390:540] = 180
        frame(hidden)
        assert not d.tracks and not d.recover.isEnabled()
        moved = raw.copy()
        moved[1205:1303, 190:350] = 27
        goal = slot(1)
        rect = ((2 * (goal.x + 80), 2 * (365 - goal.y)), (150, 50), -goal.yaw)
        cv2.fillConvexPoly(moved, cv2.boxPoints(rect).astype("int32"), (136, 196, 234))
        for _ in range(3):
            frame(moved)
        assert d.evidence.state == "cel", d.monitor.text()
        assert not d.recover.isEnabled()
    finally:
        d.camera = None
        d.close()


def test_resume_dialog(window, monkeypatch):
    import cv2

    from host.simulation.tower import slot

    from .vision import identify
    from .vision_ui import FieldEditor, QMessageBox, Vision
    from .watch import locate

    d = Vision(window)
    try:
        d.mode.setCurrentIndex(1)
        d.platform_demo()
        assert d.resume_btn.isEnabled()
        image = d.raw.copy()
        image[1125:1195, 200:360] = 27
        goal = slot(1)
        rect = ((2 * (goal.x + 80), 2 * (365 - goal.y)), (150, 50), -goal.yaw)
        cv2.fillConvexPoly(image, cv2.boxPoints(rect).astype("int32"), (136, 196, 234))
        items, _ = identify(image, locate(image), True, wide=True)
        d.tracks = list(enumerate(items, 1))
        calls = []
        monkeypatch.setattr(FieldEditor, "ask", lambda *a, **kw: ("auto", True))
        monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.No)
        monkeypatch.setattr(d.session, "plan", lambda: calls.append(d.session.resume_fields))
        d.resume_tower()
        assert not calls
        monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
        d.resume_tower()
        assert calls == ["auto"] and len(d.session.reference) == 9
    finally:
        d.reject()


def test_measure_base(window):
    from host.simulation.tower import slot

    from .vision_ui import Vision

    d = Vision(window)
    try:
        d.mode.setCurrentIndex(1)
        d.platform_demo()
        d.tracks = [(1, slot(1).obstacle())]
        d.measure_base()
        assert "@" in d.anchor
        d.map_colors()
        assert not d.anchor
    finally:
        d.reject()


def test_base_measurement_is_bound_to_its_source(window, monkeypatch, tmp_path):
    import cv2

    from .test_alignment import point
    from .test_measurement import photo
    from .vision_ui import FieldEditor, QFileDialog, QInputDialog, QMessageBox, Vision

    first, second = tmp_path / "a.png", tmp_path / "b.png"
    cv2.imwrite(str(first), photo((1, 4, -3)))
    cv2.imwrite(str(second), photo((1, 0, 0)))
    d = Vision(window)

    def open_photo(path):
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **kw: (str(path), ""))
        d.open_image()

    def measure():
        d.measure_base()
        assert d.current and d.anchor and d.sheet.isVisible() and d.report_btn.isEnabled()

    try:
        d.mode.setCurrentIndex(1)
        assert not d.report_btn.isEnabled()
        open_photo(first)
        measure()
        assert d.measurement.origin.device == "a.png" and "zdjęcie" in d.info.text()
        report = tmp_path / "pomiar.json"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: (str(report), ""))
        d.save_report()

        # Każda zmiana źródła lub kalibracji usuwa podpowiedź i raport.
        values = iter([142.5, 0, 900])
        monkeypatch.setattr(QInputDialog, "getDouble", lambda *a: (next(values), True))
        for change in (
            lambda: d.index.setValue(d.index.value() + 1),
            lambda: open_photo(second),
            d.height_setup,
            d.map_colors,
            d.stop,
            d.reset,
        ):
            open_photo(first)
            measure()
            change()
            assert not d.anchor and not d.report_btn.isEnabled() and d.sheet is None
            assert "nieważny" in d.monitor.text() or change != d.stop

        # Pozycja kamery należy do zdjęcia, dla którego ją podano.
        open_photo(first)
        d.camera_xyz, d.height_for = (142.5, 0, 900), "a.png"
        open_photo(first)
        assert d.camera_xyz
        open_photo(second)
        assert d.camera_xyz is None and "pozycję kamery" in d.monitor.text()

        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **kw: (str(report), ""))
        d.replay_report()
        assert "zgodny z raportem" in d.monitor.text() and d.measurement.origin.device == "a.png"

        # Podpowiedź z pomiaru i liczby wpisane ręcznie mają różne oznaczenia.
        d.camera_xyz, d.height_for = (142.5, 0, 900), "a.png"
        d.measure_base()
        asked = []
        monkeypatch.setattr(QMessageBox, "question", lambda *a: asked.append(a[2]) or QMessageBox.No)
        d.tracks = [point(4, 4, -3), (99, d.tracks[0][1])]
        for tail in (d.anchor, " @ 4 -3"):
            monkeypatch.setattr(FieldEditor, "ask", lambda *a, tail=tail, **kw: ("1 2 3 5" + tail, True))
            d.resume_tower()
        assert "Podstawa: pomiar • zdjęcie" in asked[0]
        assert "Podstawa: wpis ręczny, bez pomiaru" in asked[1]
    finally:
        d.reject()


def test_rejected_base_shows_which_block(window):
    from .test_alignment import point
    from .vision_ui import Vision

    d = Vision(window)
    try:
        d.mode.setCurrentIndex(1)
        d.platform_demo()
        d.tracks = [point(0, 7), point(2, 9)]
        d.measure_base()
        assert not d.anchor and "pole 3: 9.0 mm" in d.info.text()
        assert "Odrzucony" in d.sheet.verdict.text() and d.sheet.model.rowCount() == 4
        assert d.report_btn.isEnabled()
    finally:
        d.reject()

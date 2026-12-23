"""Wieża wielowarstwowa: przesunięcia, wysokości, kąty warstw, edytor pól i zgodność z trybem 9 klocków."""

from dataclasses import replace
import json
import math

import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialogButtonBox
import pytest

from host.config import BLOCK, BlockConfig, load_config
from host.simulation.tower import layer_limit, slot
from host.stand import MAT, TOWER
from host.vision.outlines import read

from .alignment import anchor_text, consistent, corners, describe, reference, rigid, target, turned
from .evidence import Evidence
from .faults import Fault
from .fields_ui import FieldEditor, Fields
from .jenga import attempt, build, capacity
from .measurement import Origin, Source, analyse, differences, load, save, take
from .resume import inspect_tower
from .scattered import plan_scattered
from .test_measurement import LENS, PHOTO
from .test_scattered import scene

CFG = load_config()
SMALL = BlockConfig(60, 20, 12, 9)
CAMERA = (200, 0, 900)

# Pole, czas [s] i kąty serw na końcu z planera sprzed etapu 429.
NINE = [
    (2, 9.2, [116.0754, 63.1099, 81.1273, 18.0174, 116.0754]),
    (1, 11.6, [118.7060, 69.1282, 90.0157, 20.8875, 118.7060]),
    (3, 11.6, [113.8602, 56.6793, 70.9669, 14.2875, 113.8602]),
]


def seen(index, dx=0.0, dy=0.0, angle=0.0, camera=CAMERA, size=BLOCK):
    """Obraz górnej ściany klocka. Rzut na wysokość jednego klocka liczy ten test, nie program."""
    b = slot(index, size)
    x, y = turned(b.x, b.y, angle)
    x, y = x + dx, y + dy
    top = b.z + size.height_mm
    scale = (camera[2] - size.height_mm) / (camera[2] - top)
    x, y = camera[0] + (x - camera[0]) * scale, camera[1] + (y - camera[1]) * scale
    return replace(b, x=x, y=y, yaw=b.yaw + angle, z=0).obstacle()


def loose():
    return [(1, scene()[0][1])]


def fields(count):
    return " ".join(str(i + 1) for i in range(count))


# Dotychczasowy tryb


def test_nine_blocks_plan_is_unchanged():
    trials, report = build(CFG, 9)
    assert [t.position + 1 for t in trials] == [2, 1, 3, 5, 4, 6, 8, 7, 9]
    assert report["completed"] == 9 and not report["rejected"]
    for trial, (field, seconds, angles) in zip(trials, NINE):
        assert trial.position + 1 == field
        assert trial.frames[-1][0] == pytest.approx(seconds, abs=1e-3)
        assert trial.last[1:6] == pytest.approx(angles, abs=1e-3)
    assert all(t.reserve == pytest.approx(12.5, abs=1e-3) for t in trials)


def test_default_model_of_nine():
    """Model bez kąta przesuwa pola dokładnie tak, jak wcześniej."""
    _, _, m = inspect_tower([(20, seen(0, 4, 1)), (22, seen(2, 5, 1))], "auto", CAMERA, measure=True)
    assert m["angles_deg"] == [0, 0, 0] and len(m["offsets_mm"]) == 3
    for i in range(9):
        b, t = slot(i), target(i, m)
        assert (t.x - b.x, t.y - b.y, t.yaw) == pytest.approx((4.5, 1, b.yaw))


# Warstwy ponad trzecią


def test_top_layer_is_built():
    index = capacity(CFG) - 2
    placed = [slot(i).obstacle() for i in range(index - 1)]
    from host.simulation.physics import Material

    trial = attempt(CFG, index, None, placed, Material(), 2.0, lambda: False)
    assert not trial.reason, trial.reason
    assert trial.frames[-1][2].center[2] == pytest.approx(15 * (index // 3) + 7.5)


@pytest.mark.parametrize("count", [0, capacity(CFG) + 1])
def test_count_is_limited_by_the_arm(count):
    with pytest.raises(ValueError, match=f"1–{capacity(CFG)}"):
        build(CFG, count)


def test_smaller_block():
    trials, report = build(replace(CFG, block=SMALL), 4)
    assert report["completed"] == 4 and report["block_mm"] == [60, 20, 12]
    assert trials[-1].frames[-1][2].center[2] == pytest.approx(18)


@pytest.mark.parametrize("layer", range(1, 6))
def test_reprojection_height_from_layer(layer):
    tracks = loose() + [(20, seen(3 * layer + 1, 2, -1))]
    _, initial, m = inspect_tower(tracks, fields(3 * layer) + f" {3 * layer + 2} @ 1 -1", CAMERA)
    assert initial[-1] == dict(field=3 * layer + 2, visible_id=20)
    assert m["offsets_mm"][layer] == pytest.approx([2, -1])
    assert m["axis_deg"] == pytest.approx(math.degrees(math.atan2(1, 15 * layer)))
    assert m["layer"] == layer + 1 and len(m["offsets_mm"]) == max(3, layer + 1)
    # Warstwa nad opisanymi leży jak podstawa.
    above = target(3 * (layer + 3), m)
    assert above.x == pytest.approx(slot(3 * (layer + 3)).x + 1)


def test_limits_from_the_model():
    options = dict(layers=layer_limit(CFG))
    last = capacity(CFG)
    with pytest.raises(Fault, match=f"od 1 do {last}"):
        inspect_tower(loose(), fields(last + 1), CAMERA, **options)
    with pytest.raises(Fault, match="kompletna"):
        inspect_tower(loose(), fields(last) + " @ 0 0", CAMERA, **options)
    with pytest.raises(Fault, match="kamery"):
        inspect_tower(loose(), fields(13) + " @ 0 0", (200, 0, 70), **options)


def test_resume_on_fourth_layer():
    trials, r = plan_scattered(CFG, loose(), resume=fields(9) + " @ 2 -1", camera=CAMERA)
    assert r["count"] == 10 and r["completed"] == 10
    goal = r["steps"][0]["target"]
    assert goal["z"] == 45 and trials[0].position == 10
    assert (goal["x"], goal["y"]) == pytest.approx((TOWER[0] + 2, TOWER[1] - 1))
    json.dumps(r, allow_nan=False)


def test_evidence_above_third_layer():
    mat = np.zeros((10, 10, 3), np.uint8)
    goal = slot(13)
    source = loose()
    Evidence(source, 1, (goal.x, goal.y), goal.yaw, goal.z + 15, CAMERA, mat)
    for top, camera in ((goal.z + 15, None), (goal.z + 14, CAMERA), (0, CAMERA)):
        with pytest.raises(Fault):
            Evidence(source, 1, (goal.x, goal.y), goal.yaw, top, camera, mat)


# Kąty


@pytest.mark.parametrize("angle", [-3, 0.4, 2, 30, 170])
def test_rigid_recovers_transform(angle):
    rng = np.random.default_rng(1)
    a = rng.uniform(-60, 60, (12, 2)) + TOWER
    b = [np.add(turned(*p, angle), (3, -2)) for p in a]
    found, shift, error = rigid(a, b)
    assert found == pytest.approx(angle) and shift == pytest.approx([3, -2]) and error < 1e-9


@pytest.mark.parametrize("visible", [(0,), (0, 2), (0, 1, 2)])
@pytest.mark.parametrize("angle", [-2.5, 1.0, 2.8])
def test_base_rotation(visible, angle):
    """Środki pól 1 i 3 przesuwają się przy obrocie, a wynik ma podać ruch środka wieży."""
    tracks = [(20 + i, seen(i, 2, -1, angle)) for i in visible]
    _, _, m = inspect_tower(tracks, "auto", CAMERA, measure=True)
    assert m["base_deg"] == pytest.approx(angle, abs=1e-6)
    assert m["base_mm"] == pytest.approx([2, -1], abs=1e-6) and m["fit_mm"] < 1e-6
    for i in (0, 4, 17):
        b, t = slot(i), target(i, m)
        assert t.yaw == pytest.approx(b.yaw + angle)
        assert (t.x, t.y) == pytest.approx(np.add(turned(b.x, b.y, angle), (2, -1)))
    assert f"obrót {angle:+.1f}°" in describe(m)


def test_small_angle_is_ignored():
    m = inspect_tower([(20, seen(0, 1, 0, 0.3))], "auto", CAMERA, measure=True)[2]
    assert m["base_deg"] == 0 and "obrót" not in describe(m)


def test_layer_has_its_own_angle():
    tracks = loose() + [(20, seen(12, 1, 0, -2)), (21, seen(14, 1, 0, -2))]
    m = inspect_tower(tracks, fields(12) + " 13 15 @ 1 0 1.5°", CAMERA)[2]
    assert m["angles_deg"] == pytest.approx([1.5, 1.5, 1.5, 1.5, -2])
    assert target(13, m).yaw == pytest.approx(88) and target(15, m).yaw == pytest.approx(1.5)
    other = inspect_tower(tracks, fields(12) + " 13 15 @ 1 0", CAMERA)[2]
    assert not consistent(m, other)


def test_angle_limit_stays():
    with pytest.raises(Fault, match="ponad 3°"):
        inspect_tower([(20, seen(1, 0, 0, 3.2))], "auto", CAMERA, measure=True)
    with pytest.raises(Fault, match="niezgodna"):
        inspect_tower([(20, seen(1, 0, 0, 2.5))], "auto @ 0 0 1°", CAMERA, measure=True)


@pytest.mark.parametrize("text", ["1 @ 0 0 4°", "1 @ 0 0 nan°", "1 @ 0 0 1", "1 @ 0 1°", "1 @ 0 0 °"])
def test_bad_angle(text):
    with pytest.raises(ValueError):
        reference(text)


def test_anchor_text_round_trip():
    assert anchor_text((2, -1)) == " @ 2.000 -1.000"
    assert reference("1 2" + anchor_text((2, -1), 1.25)) == ("1 2", (2, -1, 1.25))
    assert reference("auto @ 2 -1") == ("auto", (2, -1, 0))


def test_plan_on_rotated_base():
    trials, r = plan_scattered(CFG, loose() + [(21, seen(1, 2, 0, 2.5))], resume="auto", camera=CAMERA)
    t = trials[0]
    goal = target(t.position, r["alignment"])
    assert goal.yaw == pytest.approx(92.5, abs=0.01)
    brick = t.frames[-1][2]
    assert brick.center[:2] == pytest.approx([goal.x, goal.y], abs=0.5)
    assert abs(brick.axes[:2, 1] @ [math.cos(math.radians(goal.yaw)), math.sin(math.radians(goal.yaw))]) > 0.9999


def test_measurement_keeps_the_angle(tmp_path):
    tracks = [(20, seen(0, 1, 2, 2)), (22, seen(2, 1, 2, 2))]
    m = take(tracks, Origin(Source.DEMO, "obraz", "demo"), LENS, CAMERA)
    assert m.angle_deg == pytest.approx(2) and m.anchor.endswith("2.00°")
    save(tmp_path / "a.json", np.zeros((20, 20, 3), np.uint8), m)
    report = load(tmp_path / "a.json")[0]
    assert report["result"]["angle_deg"] == pytest.approx(2) and report["block_mm"] == [75, 25, 15]
    assert not differences(report, m)
    report["result"]["angle_deg"] = 1.5
    assert differences(report, m) == ["inny obrót podstawy"]
    del report["result"]["angle_deg"]  # raport sprzed etapu 434
    assert not differences(report, m)


def test_rotation_from_image():
    from .test_measurement import photo

    image = photo()
    cx, cy = 2 * (TOWER[0] + 80), 2 * (365 - TOWER[1])
    pixels = [
        np.rint(((corners(*turned(b.x, b.y, 2), b.yaw + 2, BLOCK) - TOWER) * [2, -2] + [cx, cy]) * 16).astype(np.int32)
        for b in (slot(0), slot(2))
    ]
    for points in pixels:
        cv2.fillConvexPoly(image, points, (136, 196, 234), cv2.LINE_AA, 4)
    m, _ = analyse(image, PHOTO)
    assert not m.error, m.error
    assert m.angle_deg == pytest.approx(2, abs=0.4)
    assert m.offset == pytest.approx((0, 0), abs=0.6)


# Wykrywanie innego klocka


def test_detection_uses_block_size():
    image = np.full((600, 480, 3), 30, np.uint8)
    for x, y, length, width in ((240, 60, 60, 20), (330, -60, 75, 25)):
        rect = ((2 * (x - MAT[0]), 2 * (MAT[1] - y)), (2 * length, 2 * width), 0)
        cv2.fillConvexPoly(image, np.rint(cv2.boxPoints(rect)).astype(np.int32), (136, 196, 234))
    for size, x in ((SMALL, 240), (BLOCK, 330)):
        faces, doubts = read(image, size=size)
        assert [round(f.x) for f in faces] == [x] and len(doubts) == 1


# Edytor pól


def test_field_table():
    m = Fields(6)
    assert (m.rowCount(), m.columnCount()) == (6, 3)
    index = m.index(3, 1)
    assert m.data(index) == "Pole 11" and m.headerData(3, Qt.Vertical) == "Warstwa 4"
    assert m.setData(index, Qt.Checked.value, Qt.CheckStateRole)
    assert m.text() == fields(9) + " 11"
    # Zdjęcie klocka z niższej warstwy usuwa wyższe, bo nie mają na czym leżeć.
    assert m.setData(m.index(1, 0), Qt.Unchecked.value, Qt.CheckStateRole)
    assert m.text() == "1 2 3 5 6"
    assert not m.setData(index, "x", Qt.EditRole)


def test_field_editor(window):
    d = FieldEditor(window, 6, "auto @ 2.000 -1.000")
    ok = d.buttons.button(QDialogButtonBox.Ok)
    try:
        assert d.auto.isChecked() and ok.isEnabled()
        d.model.setData(d.model.index(3, 0), Qt.Checked.value, Qt.CheckStateRole)
        assert d.line.text() == fields(10) + " @ 2.000 -1.000" and not d.auto.isChecked()
        d.line.setText("1 2 5")
        assert not ok.isEnabled() and "brakuje pól: 3" in d.hint.text()
        d.line.setText("1 2 3 5 @ 2 -1 1.5°")
        assert ok.isEnabled() and d.model.taken == {1, 2, 3, 5}
        for bad in ("", "19", "1 1", "x", "1 @ 2", "1 @ 0 0 9°"):
            d.line.setText(bad)
            assert not ok.isEnabled() and d.hint.text(), bad
        d.auto.setChecked(True)
        assert d.line.text().startswith("auto") and not d.model.taken
    finally:
        d.reject()

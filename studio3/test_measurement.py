from dataclasses import replace
import json

import cv2
import numpy as np
from PySide6.QtCore import Qt
import pytest

from host.simulation.stability import footprint
from host.simulation.tower import slot
from host.vision.platform import TOP

from .alignment import Misaligned, nominal_frame
from .base_ui import COLUMNS, Deviations, caption
from .measurement import Origin, Source, analyse, differences, load, main, picture, replay, save, take
from .scattered import demo_scattered
from .test_alignment import point
from .vision import Profile

PHOTO = Origin(Source.PHOTO, "stół.jpg", "ab" * 32, "2026-12-23T07:00:00+01:00")
LENS = Profile((900, 1500), [])


def photo(*moved):
    """Platforma z klockami podstawy przesuniętymi o podane mm. Rysuje je niezależny kod OpenCV."""
    image = demo_scattered()
    image[1125:1195, 200:360] = 27  # usuń klocek, żeby razem było ich najwyżej 9
    for index, dx, dy in moved:
        b = slot(index)
        block = footprint(replace(b, x=b.x + dx, y=b.y + dy))
        corners = (block - [-80, TOP]) * [2, -2]
        cv2.fillConvexPoly(image, np.rint(corners * 16).astype(np.int32), (136, 196, 234), cv2.LINE_AA, 4)
    return image


def test_photo_measurement():
    m, mat = analyse(photo((1, 4, -3)), PHOTO)
    assert m.offset == pytest.approx((4, -3), abs=0.6) and not m.error
    (row,) = m.blocks
    assert row["field"] == 2 and row["shift_mm"] == pytest.approx(5, abs=0.6)
    view = picture(mat, m.blocks)
    assert view.shape == (840, 840, 3)
    assert (view == (235, 215, 60)).all(axis=2).sum() > 300  # obrys nominalny
    assert (view == (60, 190, 255)).all(axis=2).sum() > 300  # obrys zmierzony


def test_report_replays_without_camera(tmp_path, capsys):
    image = photo((0, 3, 1))
    m, _ = analyse(image, PHOTO, (142.5, 0.0, 900.0))
    path = tmp_path / "pomiar żółty.json"
    save(path, image, m)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["source"] == "zdjęcie" and data["measured"] and data["accepted"]
    assert data["device"] == dict(name="stół.jpg", session="ab" * 32, file_time=PHOTO.file_time)
    assert data["camera_xyz_mm"] == [142.5, 0, 900] and data["result"]["max_mm"] > 0
    assert m.time == data["time"] and "+" in data["time"][19:] or "-" in data["time"][19:]
    report, again, _, found = replay(path)
    assert not found and again.offset == pytest.approx(m.offset) and again.context == m.context
    main([str(path)])
    assert "Zgodne z raportem" in capsys.readouterr().out
    with pytest.raises(ValueError, match="nową nazwę"):
        save(path, image, m)
    # Zmieniony wynik zostaje wykryty.
    data["result"]["offset_mm"][0] += 1
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(SystemExit):
        main([str(path)])
    assert differences(data, m) == ["inne przesunięcie podstawy"]


def test_damaged_reports_are_refused(tmp_path):
    image = photo((0, 3, 1))
    m, _ = analyse(image, PHOTO)
    path = tmp_path / "a.json"
    save(path, image, m)
    good = json.loads(path.read_text(encoding="utf-8"))

    def change(**kw):
        path.write_text(json.dumps({**good, **kw}), encoding="utf-8")

    for bad in (
        dict(version=2),
        dict(source="kryształowa kula"),
        dict(image=None),
        dict(image=dict(good["image"], file="../a.png")),
        dict(camera_xyz_mm=[1, 2]),
        dict(blocks=[dict(field=1)]),
        dict(result=[]),
    ):
        change(**bad)
        with pytest.raises(ValueError):
            load(path)
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="Niepoprawny raport"):
        load(path)
    change()
    (tmp_path / "a.png").write_bytes(b"inny obraz")
    with pytest.raises(ValueError, match="różni się"):
        load(path)


def test_rejected_measurement_names_the_block():
    m = take([point(0, 7), point(2, 9)], PHOTO, LENS, None)
    assert m.offset is None and m.anchor == "" and "pole 3" in m.error
    summary = m.summary()
    assert summary["mean_mm"] == pytest.approx(8, abs=0.2) and summary["max_mm"] == pytest.approx(9, abs=0.2)
    assert m.report()["accepted"] is False
    json.dumps(m.report(), allow_nan=False)


def test_context_changes_with_every_calibration_input():
    m = take([point(0, 1)], PHOTO, LENS, None)
    matrix = [[800, 0, 450], [0, 800, 750], [0, 0, 1]]
    others = [
        replace(m, origin=replace(PHOTO, session="cd" * 32)),
        replace(m, origin=Origin(Source.CAMERA, "kamera 1", "x")),
        replace(m, camera_xyz=(0, 0, 900)),
        replace(m, profile=Profile((900, 1500), [], matrix, [0.1, 0, 0, 0])),
        replace(m, profile=Profile((1500, 900), [])),
    ]
    assert len({str(x.context) for x in [m, *others]}) == 6
    assert replace(m, profile=Profile((900, 1500), [[1, 2]])).context == m.context


def test_table_shows_each_block_and_limits():
    with pytest.raises(Misaligned) as error:
        from .resume import inspect_tower

        inspect_tower([point(0, 7), point(2, -9)], "auto", (0, 0, 800), measure=True)
    table = Deviations(error.value.blocks)
    assert (table.rowCount(), table.columnCount()) == (4, len(COLUMNS))
    text = [[table.data(table.index(r, c)) for c in range(7)] for r in range(4)]
    assert text[1][:5] == ["3", "22", "−9,0", "0,0", "9,0"] or text[1][3] == "−0,0"
    assert text[2][0] == "Średnia" and text[3][0] == "Maksimum" and text[3][4] == "9,0"
    red = [table.data(table.index(r, 4), Qt.BackgroundRole) is not None for r in range(4)]
    assert red == [False, True, False, True]
    assert Deviations([]).rowCount() == 0


def test_demo_is_not_called_measurement():
    m = take([point(0, 1)], Origin(Source.DEMO, "obraz wbudowany", "demo"), LENS, None)
    assert not m.report()["measured"] and "nie jest pomiar" in caption(m)
    assert Source.MANUAL.label == "wpis ręczny, bez pomiaru" and not Source.MANUAL.measured


def test_nominal_frame_surrounds_slot():
    mesh = nominal_frame(0).reshape(-1, 3)
    center = mesh.min(0) / 2 + mesh.max(0) / 2
    assert center[:2] == pytest.approx([slot(0).x, slot(0).y]) and mesh[:, 2].max() == 3

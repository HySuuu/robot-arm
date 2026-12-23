from dataclasses import replace
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from host.config import load_config
from host.simulation.sorting import schedule
from host.ui.sorting import Sorting
from host.vision.sorting import example, scan

CFG = load_config()


def test_mat_perspective():
    img, corners = example()
    target = np.float32([[60, 50], [590, 17], [617, 650], [30, 590]])
    frame = cv2.warpPerspective(img, cv2.getPerspectiveTransform(np.float32(corners), target), (650, 700))
    items, _ = scan(frame, target)
    assert [b.color for b in items] == ["niebieski", "czerwony", "zielony"]
    assert [b.shape for b in items] == ["kwadrat", "koło", "prostokąt"]
    assert [b.x for b in items] == pytest.approx([215, 265, 315], abs=1)
    assert [b.y for b in items] == pytest.approx([-100] * 3, abs=1)


def test_rotated_rectangle():
    img, corners = example()
    img[:] = 220
    box = cv2.boxPoints(((250, 400), (84, 44), 30))
    cv2.fillConvexPoly(img, box.astype(np.int32), (0, 0, 180))
    items, _ = scan(img, corners)
    assert items[0].yaw == pytest.approx(150, abs=1)
    assert items[0].length == pytest.approx(42, abs=1)


def test_invalid_input():
    img, corners = example()
    with pytest.raises(ValueError):
        scan(img, corners[::-1])
    img[:] = 150
    assert not scan(img, corners)[0]
    cv2.rectangle(img, (0, 5), (50, 65), (0, 0, 255), -1)
    with pytest.raises(ValueError):
        scan(img, corners)


@pytest.mark.parametrize("shape,y", [(False, [15, 135, 75]), (True, [75, 135, 15])])
def test_paths(shape, y):
    items, _ = scan(*example())
    moves = schedule(items, CFG, shape)
    assert [(m.target.x, m.target.y) for m in moves] == [(220, v) for v in y]
    for i, m in enumerate(moves):
        assert m.frame(0)[1] == m.source
        assert m.frame(m.duration)[1] == m.target
        assert max(m.frame(t)[1].z for t in np.linspace(0, m.duration, 30)) > 45
        if i:
            assert m.rows[0] == moves[i - 1].rows[-1]


def test_occupied_and_capacity():
    a, b, c = scan(*example())[0]
    with pytest.raises(ValueError, match="Zajęte"):
        schedule([a, replace(b, x=220, y=15)], CFG)
    with pytest.raises(ValueError, match="dwa"):
        schedule([a, replace(b, color=a.color), replace(c, color=a.color)], CFG)
    with pytest.raises(ValueError):
        schedule([], CFG)


def test_stop_restores_scene():
    ui = Sorting.__new__(Sorting)
    ui.app = Mock()
    ui.info = Mock()
    ui.app.live.session = None
    ui.original = ui.timer = None
    ui.app.cfg = CFG
    ui.panel = ui.app.tabs.select.return_value = "sort"
    ui.blocks = scan(*example())[0]
    original = ui.app.objects
    ui.start(False)
    assert ui.checked == 4 and ui.timer is not None
    ui.stop()
    assert ui.app.objects is original and ui.timer is None
    ui.app.root.after_cancel.assert_called_once()


def test_empty_calibration_and_reuse():
    ui = Sorting.__new__(Sorting)
    ui.image, ui.corners = example()
    ui.image[:] = 190
    ui.picture = Mock()
    ui.info = Mock()
    ui.listbox = Mock()
    ui.ready = lambda: True
    ui.original = None
    ui.analyze()
    assert not ui.blocks
    ui.image, _ = example()
    ui.corners = []
    ui.reuse()
    assert len(ui.blocks) == 3
    ui.image = ui.image[1:]
    ui.blocks = []
    ui.reuse()
    assert not ui.blocks

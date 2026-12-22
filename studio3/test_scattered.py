from dataclasses import replace
import json

import cv2
import pytest

from host.config import load_config
from host.simulation.tower import slot

from .scattered import demo_scattered, plan_scattered, validate_sources
from .vision import identify
from .watch import locate


def scene():
    img = demo_scattered()
    items, _ = identify(img, locate(img), True, wide=True)
    return list(enumerate(items, 1))


def test_turn():
    img = cv2.rotate(demo_scattered(), cv2.ROTATE_90_CLOCKWISE)
    items, _ = identify(img, locate(img), True, wide=True)
    assert len(items) == 9
    assert items[0].x == pytest.approx(80, abs=1)


def test_tower_from_board():
    tracks = scene()
    trials, r = plan_scattered(load_config(), tracks)
    assert len(trials) == r["completed"] == 9
    assert sorted(t["id"] for t in r["steps"]) == list(range(1, 10))
    assert sorted(t.position for t in trials) == list(range(9))
    for step, trial in zip(r["steps"], trials):
        item = dict(tracks)[step["id"]]
        assert trial.frames[0][2].center[:2] == pytest.approx([item.x, item.y])
        assert step["margin_mm"] >= 2 and not trial.reason
    json.dumps(r, allow_nan=False)


def test_exclusions():
    tracks = scene()
    with pytest.raises(ValueError, match="podstawę"):
        validate_sources([(4, slot(0).obstacle())])
    with pytest.raises(ValueError, match="nakłada"):
        validate_sources([tracks[0], (10, tracks[0][1])])
    with pytest.raises(ValueError, match="poza"):
        validate_sources([(10, replace(tracks[0][1], x=380))])
    with pytest.raises(InterruptedError):
        plan_scattered(load_config(), tracks, lambda: True)


def test_partial():
    _, r = plan_scattered(load_config(), scene(), budget=1)
    assert r["completed"] == 1 and r["count"] == 9 and r["attempts"] == 1

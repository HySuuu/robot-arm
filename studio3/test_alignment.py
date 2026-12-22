from dataclasses import replace
import json
from math import atan2, degrees

import pytest

from host.config import load_config
from host.simulation.tower import slot

from .alignment import consistent, reference, target
from .resume import inspect_tower
from .scattered import plan_scattered
from .test_scattered import scene


def point(i, x=0, y=0):
    b = slot(i).obstacle()
    scale = 785 / (785 - b.z)
    return (20 + i, replace(b, x=(b.x + x) * scale, y=(b.y + y) * scale, z=0))


def upper(dx):
    return inspect_tower(scene()[:1] + [point(4, dx, -1)], "1 2 3 5 @ 2 -1", (0, 0, 800))[2]


def test_axis():
    m = upper(4)
    assert m["risk"] == "uwaga"
    assert m["axis_deg"] == pytest.approx(degrees(atan2(2, 15)))
    assert target(3, m).x == pytest.approx(slot(3).x + 4)
    assert target(6, m).x == pytest.approx(slot(6).x + 2)
    assert not consistent(m, upper(2))
    assert consistent(m, upper(4.1))
    with pytest.raises(ValueError, match="Odchylenie"):
        upper(5.5)


def test_base():
    m = inspect_tower([point(0, 4), point(2, 6)], "auto", measure=True)[2]
    assert m["offsets_mm"][0] == pytest.approx([5, 0])
    assert m["axis_deg"] is None
    with pytest.raises(ValueError, match="Niespójne"):
        inspect_tower([point(0, 1), point(2, 6)], "auto", measure=True)
    with pytest.raises(ValueError, match="ponad 8"):
        inspect_tower([point(0, 9)], "auto", measure=True)


@pytest.mark.parametrize("text", ["auto @ nan 1", "1 @ 9 2", "1 @ 0", "1 @ 2 3 4"])
def test_reference(text):
    with pytest.raises(ValueError):
        reference(text)


def test_moved_plan():
    trials, r = plan_scattered(load_config(), scene()[:1] + [point(1, 5, -2)], resume="auto")
    t = trials[0]
    b = slot(t.position)
    assert t.position in (0, 2)
    assert r["steps"][0]["target"]["x"] == pytest.approx(b.x + 5)
    assert t.frames[-1][2].center[:2] == pytest.approx([b.x + 5, b.y - 2], abs=0.5)
    json.dumps(r, allow_nan=False)

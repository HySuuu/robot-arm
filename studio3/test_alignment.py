from dataclasses import replace
import json
from math import atan2, degrees, hypot

import pytest

from host.config import load_config
from host.simulation.tower import slot

from .alignment import Misaligned, consistent, describe, reference, target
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


def measure(*points):
    return inspect_tower([point(*p) for p in points], "auto", measure=True)[2]


def test_average_does_not_hide_one_block():
    """7 i 9 mm dają średnio 8 mm i różnicę 1 mm od średniej, więc sama średnia przeszłaby limit."""
    with pytest.raises(Misaligned, match="pole 3: 9.0 mm") as error:
        measure((0, 7), (2, 9))
    rows = error.value.blocks
    assert [r["shift_mm"] for r in rows] == pytest.approx([7, 9])
    assert [r["spread_mm"] for r in rows] == pytest.approx([1, 1])
    assert "pole 1" not in str(error.value)


@pytest.mark.parametrize("a,b", [((7, 0), (0, 0)), ((8, 0), (6, 0)), ((4.8, 6.4), (4.8, 6)), ((-8, 0), (-7, 0))])
def test_limits_accept_whole_range(a, b):
    points = [(0, *a)] if b == (0, 0) else [(0, *a), (2, *b)]
    m = measure(*points)
    shifts = [hypot(x, y) for _, x, y in points]
    assert m["max_mm"] == pytest.approx(max(shifts))
    assert m["mean_mm"] == pytest.approx(sum(shifts) / len(shifts))
    assert m["reference_source"] == "pomiar"


@pytest.mark.parametrize("bad", [(8.05, 0), (0, -8.05), (5.7, 5.7), (9, 0)])
def test_each_block_is_checked(bad):
    """Klocek poza limitem jest odrzucany niezależnie od pola i od wyniku sąsiada."""
    for field, other in ((0, 2), (2, 0), (1, 0)):
        near = [v * 6.9 / hypot(*bad) for v in bad]
        with pytest.raises(Misaligned, match=rf"pole {field + 1}: ") as error:
            measure((field, *bad), (other, *near))
        assert f"pole {other + 1}" not in str(error.value)


def test_rows_do_not_depend_on_estimate():
    m = measure((0, 3, 4), (2, 4, 4))
    first, second = m["blocks"]
    assert first["offset_mm"] == pytest.approx([3, 4]) and first["shift_mm"] == pytest.approx(5)
    assert second["nominal_mm"] == [slot(2).x, slot(2).y] and second["id"] == 22
    assert m["offsets_mm"][0] == pytest.approx([3.5, 4]) and m["residual_mm"] == pytest.approx(0.5)


def test_typed_reference_is_not_a_measurement():
    assert upper(4)["reference_source"] == "wpis ręczny, bez pomiaru"
    assert "wpis ręczny" in describe(upper(4))

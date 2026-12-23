from dataclasses import replace
import json
from math import cos, radians, sin

import cv2
import numpy as np
import pytest

from host.simulation.tower import Block, route, slot

from .scattered import demo_scattered
from .scene_diff import Change, compare
from .tolerance import Jaws, main
from .vision import identify
from .watch import locate

A = Block(180, -95, 40).obstacle()
B = Block(255, -75, 25).obstacle()


def moved(obj, along=0.0, across=0.0, turn=0.0):
    c, s = cos(radians(obj.yaw)), sin(radians(obj.yaw))
    return replace(obj, x=obj.x + along * c - across * s, y=obj.y + along * s + across * c, yaw=obj.yaw + turn)


def change(new, old=A):
    (item,) = compare([(1, old)], [(1, new)]).items
    return item


def test_jaws_match_planned_route():
    """Rozwarcie w modelu tolerancji odpowiada trasie, którą układa planer."""
    from host.config import load_config

    cfg = load_config()
    rows = route(cfg, slot(0), slot(1))
    grip = {round(cfg.gripper.w_center + (r[6] - 90) * cfg.gripper.mm_per_deg * cfg.gripper.direction, 1) for r in rows}
    assert max(grip) == Jaws().open_mm and min(grip) == Jaws().length_mm


@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize("yaw", [0, 40, 90, 179])
def test_shift_of_4_9_mm(sign, yaw):
    """Wzdłuż chwytu szczęki wyrównają 4,9 mm. W poprzek błąd trafiłby do wieży."""
    block = replace(A, yaw=yaw)
    assert change(moved(block, along=4.9 * sign), block).change is Change.SAME
    assert change(moved(block, along=5.1 * sign), block).change is Change.MOVED
    item = change(moved(block, across=4.9 * sign), block)
    assert item.change is Change.MOVED and "w poprzek chwytu o 4.9 mm" in item.note
    assert item.shift_mm == pytest.approx(4.9)
    assert change(moved(block, across=1.4 * sign), block).change is Change.SAME


@pytest.mark.parametrize(
    "turn,expected",
    [(0, True), (2.9, True), (-2.9, True), (3.1, False), (-3.1, False), (90, False), (177.1, True), (180, True), (176.9, False), (-183, True)],
)
def test_angle_limits(turn, expected):
    assert (change(moved(A, turn=turn)).change is Change.SAME) == expected


def test_rotation_reduces_allowed_shift():
    jaws = Jaws()
    angles = np.linspace(0, 18, 50)
    limits = [jaws.along(a) for a in angles]
    assert limits[0] == pytest.approx(5) and (np.diff(limits) < 0).all()
    # Niezależnie: rzut narożników obróconego klocka na oś zamykania.
    for a in (0, 3, 10):
        corners = cv2.boxPoints(((0, 0), (75, 25), a))
        assert jaws.along(a) == pytest.approx((87 - np.ptp(corners[:, 0])) / 2 - 1, abs=1e-4)
    assert Jaws(play_mm=2).along() == pytest.approx(4) and Jaws(76, 5).along() == 0


def test_measured_jaws(capsys):
    main(["--open", "85.5", "--play", "0.5"])
    assert "Wzdłuż chwytu: 4.0 mm" in capsys.readouterr().out
    for bad in (["--open", "70"], ["--play", "nan"], ["--open", "95"]):
        with pytest.raises(SystemExit):
            main(bad)


def test_swapped_numbers_keep_positions():
    diff = compare([(1, A), (2, B)], [(2, A), (1, B)])
    assert diff.same and [(i.before, i.after) for i in diff.items] == [(1, 2), (2, 1)]
    assert compare([(1, A)], [(9, A)]).same


def test_ambiguous_swap_blocks():
    """Dwa równoległe klocki przesunięte o pół podziałki pasują do siebie na dwa sposoby."""
    first = Block(200, -100, 0).obstacle()
    row = [first, replace(first, y=-74)]
    after = [replace(b, y=b.y + 13) for b in row]
    diff = compare(list(enumerate(row, 1)), [(5, after[0])])
    assert diff.blocked and all(i.change is Change.AMBIGUOUS for i in diff.items)
    assert not compare(list(enumerate(row, 1)), list(enumerate(row, 1))).blocked


def scene(image):
    items, mat = identify(image, locate(image), True, wide=True)
    return list(enumerate(items, 1)), mat


def erase(image, obj):
    points = (cv2.boxPoints(((obj.x + 80, 365 - obj.y), (81, 31), -obj.yaw)) * 2).astype(np.int32)
    cv2.fillConvexPoly(image, points, (27, 27, 27))
    return image


def test_hidden_is_not_removed():
    image = demo_scattered()
    before, mat = scene(image)
    key, target = next((k, o) for k, o in before if abs(o.x - 250) < 2 and abs(o.y + 5) < 2)
    center = (round(2 * (target.x + 80)), round(2 * (365 - target.y)))

    def look(change_image):
        after, now = scene(change_image)
        return {i.before or -i.after: i.change for i in compare(before, after, mat, now).items}[key]

    assert look(erase(image.copy(), target)) is Change.MISSING
    hand = image.copy()
    cv2.circle(hand, center, 70, (120, 140, 190), -1)
    assert look(hand) is Change.HIDDEN
    # Ciemny rękaw w kolorze zbliżonym do płyty, wychodzący poza klocek.
    sleeve = image.copy()
    cv2.rectangle(sleeve, (center[0] - 60, center[1] - 110), (center[0] + 60, center[1] + 110), (85, 85, 85), -1)
    assert look(sleeve) is Change.HIDDEN
    # Mały przedmiot na klocku: detektor gubi kontur, ale miejsce nie jest puste.
    small = image.copy()
    cv2.circle(small, center, 26, (27, 27, 27), -1)
    after, now = scene(small)
    found = {i.before: i.change for i in compare(before, after, mat, now).items}[key]
    assert found is not Change.MISSING
    # Bez obrazów przyczyna pozostaje nieznana.
    assert compare(before, [t for t in before if t[0] != key]).blocked


def test_every_block_can_be_removed_and_returned():
    image = demo_scattered()
    before, mat = scene(image)
    for key, obj in before:
        after, now = scene(erase(image.copy(), obj))
        diff = compare(before, after, mat, now)
        assert {i.before: i.change for i in diff.items if i.change is not Change.SAME} == {key: Change.MISSING}
        back = compare(after, before, now, mat)
        assert [i.change for i in back.items if i.change is not Change.SAME] == [Change.NEW]
        assert not diff.blocked and not diff.same


def test_report_names_changed_element():
    diff = compare([(1, A), (2, B)], [(1, A), (7, moved(B, across=6))])
    data = json.loads(json.dumps(diff.report(), allow_nan=False, ensure_ascii=False))
    assert not data["same"] and not data["blocked"]
    row = data["changes"][1]
    assert (row["before"], row["after"], row["change"]) == (2, 7, "przesunięty")
    assert row["shift_mm"] == pytest.approx(6) and len(data["before"]) == len(data["after"]) == 2
    assert "ID 2" in str(diff) and "ID 1" not in str(diff)

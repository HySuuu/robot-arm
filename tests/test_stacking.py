"""Statyka wieży z różnych klocków, błędy odłożenia i kolejność odporna na tolerancje."""

from dataclasses import replace
import math

import numpy as np
import pytest

from host.config import BLOCK, load_config
from host.simulation.stability import margin
from host.simulation.stacking import (
    FAIL,
    Piece,
    Spread,
    nominal,
    read_set,
    resting,
    robust_order,
    simulate,
    stack,
)
from host.simulation.tower import slot

EXACT = Spread(0, 0, 0, 0, 0, 0, 0)


def heavy(grams, com=(0.0, 0.0), **size):
    return Piece(replace(BLOCK, mass_g=grams, **size), com)


@pytest.mark.parametrize("order", [[1, 0, 2, 4, 3, 5], [0, 1, 2, 3], [0, 2, 1, 4], [1, 0, 2, 3, 5]])
def test_equal_blocks_match_existing_margin(order):
    history, _ = stack(order, nominal(len(order)))
    for n in range(1, len(order) + 1):
        assert history[n - 1] == pytest.approx(margin([slot(i) for i in order[:n]]), abs=1e-3)


def test_center_of_mass_is_weighted():
    _, t = stack([1, 0, 2, 4], [heavy(18), heavy(18), heavy(18), heavy(54, (6, -3))])
    first, second = t.supports()
    assert second.center == pytest.approx((235 + 6, 115 - 3)) and second.mass_g == 54
    assert first.center == pytest.approx((235 + 3, 115 - 1.5)) and first.mass_g == 108
    assert first.margin == pytest.approx(37.5 - 3)
    assert second.margin == pytest.approx(12.5 - 3)
    report = first.report()
    assert report["layer"] == 1 and len(report["polygon_mm"]) >= 4


def test_heavy_side_reduces_margin():
    order = [1, 0, 2]
    light = stack(order, nominal(3))[0][-1]
    uneven = stack(order, [heavy(18), heavy(60, (0, 11)), heavy(18)])[0][-1]
    assert uneven == pytest.approx(1.5) and light == pytest.approx(12.5)


def test_support_polygon_of_one_block():
    """Na jednym środkowym klocku środek masy musi leżeć nad jego szerokością 25 mm."""
    order = [1, 4]
    t = stack(order, [heavy(18), heavy(18, (12, 0))])[1]
    assert t.margin == pytest.approx(0.5)
    t = stack(order, [heavy(18), heavy(18, (13, 0))])[1]
    assert t.margin == FAIL


def test_beam_rests_on_highest_supports():
    side = [(-37.5, -12.5), (-12.5, 12.5), (12.5, 37.5)]
    flat = [(a, b, 15.0) for a, b in side]
    assert resting(flat, 0) == ([0, 1, 2], (-37.5, 37.5))
    low = [(a, b, h) for (a, b), h in zip(side, (15, 14.5, 15))]
    assert resting(low, 0) == ([0, 2], (-37.5, 37.5))
    high = [(a, b, h) for (a, b), h in zip(side, (14.5, 15, 14.5))]
    assert resting(high, 0) == ([1], (-12.5, 12.5))
    # Lewa podpora najwyższa: klocek pochyla się na jej krawędzi i dalekim końcu prawej.
    tilted = [(a, b, h) for (a, b), h in zip(side, (15, 14.5, 14.5))]
    assert resting(tilted, 0) == ([0, 2], (-12.5, 37.5))
    assert resting(flat, 38) is None


def test_height_difference_removes_supports():
    pieces = nominal(4)
    pieces[0] = heavy(18, height_mm=15.5)  # środek wyższy, następna warstwa opiera się tylko na nim
    t = stack([1, 0, 2, 4], pieces)[1]
    assert np.ptp(t.supports()[1].polygon[:, 0]) == pytest.approx(25, abs=0.01)
    assert np.ptp(stack([1, 0, 2, 4], nominal(4))[1].supports()[1].polygon[:, 0]) == pytest.approx(
        75, abs=0.01
    )


def test_simulation_is_repeatable_and_exact_without_errors():
    order = [1, 0, 2, 4, 3, 5]
    exact, hits = simulate(order, spread=EXACT, samples=20)
    assert exact == pytest.approx(12.5) and not hits.any()
    a, b = (simulate(order, samples=40, seed=7)[0] for _ in range(2))
    assert np.array_equal(a, b)
    assert (np.diff(a, axis=1) <= 0).all()  # zapas liczony od początku budowy


def test_larger_error_means_smaller_margin():
    order = [1, 0, 2, 4, 3, 5, 7, 6, 8]
    values = [
        np.percentile(simulate(order, spread=Spread(xy_mm=s), samples=150)[0][:, -1], 5) for s in (0.2, 1, 3)
    ]
    assert values[0] > values[1] > values[2]


def test_gap_reduces_neighbour_hits():
    order = [1, 0, 2]
    share = [
        (simulate(order, replace(BLOCK, gap_mm=g), Spread(xy_mm=0.3, turn_deg=0), 200)[1] > 0).mean()
        for g in (0, 1, 1.5)
    ]
    assert share[0] > 0.7 and share[0] > share[1] > share[2]


def test_gap_from_config(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("block: {gap_mm: 1.5}", encoding="utf-8")
    size = load_config(path).block
    assert slot(2, size).x - slot(1, size).x == 26.5
    for bad in ("1.6", "-1", ".inf"):
        path.write_text(f"block: {{gap_mm: {bad}}}", encoding="utf-8")
        with pytest.raises(ValueError, match="block"):
            load_config(path)


def test_robust_order():
    order, value = robust_order(6, samples=30)
    assert sorted(order[:3]) == [0, 1, 2] and sorted(order[3:]) == [3, 4, 5]
    assert robust_order(6, samples=30) == (order, value)
    # Ciężki klocek z mocno przesuniętym środkiem masy: szukanie nie może być gorsze niż stała kolejność.
    pieces = [heavy(18), heavy(40, (8, 0)), heavy(18), heavy(18), heavy(40, (-8, 0))]
    order, value = robust_order(5, spread=EXACT, pieces=pieces, samples=1)
    assert value >= stack([1, 0, 2, 4, 3], pieces)[0][-1] - 1e-6
    assert value == pytest.approx(min(stack(order, pieces)[0]), abs=1e-6)
    with pytest.raises(ValueError, match="potrzeba"):
        robust_order(6, pieces=pieces)
    with pytest.raises(InterruptedError):
        robust_order(3, cancel=lambda: True)


def test_set_file():
    pieces = read_set("blocks:\n  - {id: 7, mass_g: 17.2, com_mm: [1, -0.5]}\n  - {height_mm: 14.8}\n")
    assert pieces[0].id == 7 and pieces[0].mass_g == 17.2 and pieces[0].com == (1, -0.5)
    assert pieces[1].id == 2 and pieces[1].size == replace(BLOCK, height_mm=14.8)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "blocks: []",
        "blocks: [1]",
        "blocks: [{masa: 1}]",
        "blocks: [{mass_g: 0}]",
        "blocks: [{mass_g: .nan}]",
        "blocks: [{mass_g: x}]",
        "blocks: [{com_mm: [1]}]",
        "blocks: [{com_mm: [40, 0]}]",
        "blocks: [{id: 1}, {id: 1}]",
        "blocks: [",
    ],
)
def test_bad_set(text):
    with pytest.raises(ValueError):
        read_set(text)


def test_bad_spread():
    for bad in (-1, math.nan):
        with pytest.raises(ValueError):
            Spread(xy_mm=bad)

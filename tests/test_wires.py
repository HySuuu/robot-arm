"""Kapsuły przewodów używane przez planer."""

import numpy as np
import pytest

from host.config import load_config
from host.simulation.assembly import assembly
from host.simulation.hardware_view import hardware
from host.simulation.wires import capsules, segment_box, wire_gap, wire_hits

CFG = load_config()


def test_segment_box_distance():
    rng = np.random.default_rng(4)
    a, b = rng.uniform(-30, 30, (2, 200, 3))
    turn, _ = np.linalg.qr(rng.normal(size=(3, 3)))
    box = np.array([3.0, -2, 1]), turn, np.array([5.0, 8, 3])
    points = a + np.linspace(0, 1, 2001)[:, None, None] * (b - a)
    local = (points - box[0]) @ turn
    sampled = np.linalg.norm(local - np.clip(local, -box[2], box[2]), axis=2).min(0)
    exact = segment_box(a, b, box)
    assert np.all(exact <= sampled + 1e-6) and np.allclose(exact, sampled, atol=0.03)
    assert (exact < 1e-6).any() and (exact > 1).any()


def test_zero_length_segment():
    point = np.array([[10.0, 0, 0]])
    assert segment_box(point, point, (np.zeros(3), np.eye(3), np.ones(3))) == pytest.approx([9])


@pytest.mark.parametrize("q", [CFG.rest_angles, [30, 100, 60, 20, 140, 50]])
def test_capsules_enclose_drawn_wires(q):
    frames = assembly(q, CFG)[0].frames
    starts, ends, radii, names = capsules(frames)
    drawn = hardware(frames)
    assert "zasilanie0" not in names and {"wiazka0", "wiazka2", "chwytak_kabel", "odgalezienie4"} <= set(
        names
    )
    for name in dict.fromkeys(names):
        own = [i for i, n in enumerate(names) if n == name]
        for vertex in drawn[name][0].reshape(-1, 3)[::7]:
            step = ends[own] - starts[own]
            t = np.einsum("ij,ij->i", vertex - starts[own], step) / np.maximum(1e-9, (step**2).sum(1))
            near = starts[own] + np.clip(t, 0, 1)[:, None] * step
            assert np.linalg.norm(vertex - near, axis=1).min() <= radii[own[0]] + 0.01


def test_slack_widens_space():
    frames = assembly(CFG.rest_angles, CFG)[0].frames
    space = starts, ends, radii, names = capsules(frames)
    i = names.index("wiazka2")
    box = (starts[i] + ends[i]) / 2 + [40.0, 0, 0], np.eye(3), np.full(3, 1.0)
    gap = min(segment_box(starts, ends, box) - radii)
    assert gap > 0
    assert wire_gap(space, box, 60) == pytest.approx(gap) and wire_gap(space, box, gap / 2) == gap / 2
    assert not wire_hits(space, [box], gap - 0.1)
    assert wire_hits(space, [box], gap + 0.1)
    assert wire_hits(space, []) == []

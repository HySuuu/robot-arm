import json

import numpy as np
import pytest

from host.config import load_config
from host.simulation.assembly import assembly, draw_model
from host.simulation.physics import Transfer
from host.simulation.show import Stats, jenga, read_moves, sample, validate


@pytest.mark.parametrize("width", [25, 75])
@pytest.mark.parametrize("reverse", [False, True])
def test_transfer(width, reverse):
    cfg = load_config()
    rows = jenga(cfg, reverse, width)
    centers = []
    simulation = Transfer(rows, cfg, width)
    for phase, row in enumerate(rows):
        angles = row[1:]
        parts, tip, gap = assembly(angles, cfg)
        state = simulation.advance(sum(r[0] for r in rows[1 : phase + 1]))
        brick = state(tip, parts.frames[2])
        centers.append(brick.mean((0, 1)))
        assert brick[:, :, 2].min() >= -1e-6
        if phase in (2, 3, 4, 5):
            assert gap == pytest.approx(width)
        if phase == 3:
            image, _ = draw_model(angles, cfg, prop=lambda t, a, b=brick: b)
            assert image.shape == (640, 860, 3)
    assert state.placed(rows[-1][1])
    assert np.allclose(centers[0], centers[2])
    assert np.allclose(centers[5], centers[-1])
    assert centers[0][1] * centers[-1][1] < 0
    assert centers[3][2] == pytest.approx(49.5)


def test_play(tmp_path):
    cfg = load_config()
    rows = jenga(cfg)
    path = tmp_path / "motion.json"
    path.write_text(json.dumps(rows))
    assert read_moves(path, cfg) == rows
    assert np.allclose(sample(rows, 0.7)[1], np.mean(np.array(rows[:2])[:, 1:], 0))
    assert sample(rows, 100) == (len(rows), rows[-1][1:])
    stats = Stats()
    stats.observe(np.zeros(3), np.array([3, 4, 0]), True)
    assert stats.distance == 5 and stats.warnings == 1


@pytest.mark.parametrize("v", [True, float("nan"), float("inf"), -1, 61, None, "1"])
def test_invalid(v):
    cfg = load_config()
    rows = jenga(cfg)
    rows[1][0] = v
    with pytest.raises(ValueError):
        validate(rows, cfg)
    rows[1][0] = 1
    rows[1][2] = 180
    with pytest.raises(ValueError):
        validate(rows, cfg)

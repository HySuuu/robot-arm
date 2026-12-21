import numpy as np
import pytest

from host.config import load_config

from .blocks import compile_blocks
from .trajectory import limits, prepare, segment


def test_full_sweep():
    cfg = load_config()
    start = [10, *cfg.rest_angles[1:]]
    frames = compile_blocks(cfg, start, [("Oś", "1 170")], [])
    q = np.array([start] + [pose for pose, _ in frames])
    assert q[-1, 0] == 170
    for limit in limits(cfg):
        q = np.diff(q, axis=0) / 0.04
        assert np.all(np.abs(q) <= limit + 1e-8)


def test_same_progress_and_approach():
    cfg = load_config()
    a = cfg.rest_angles
    b = [150, 85, *a[2:]]
    path = list(segment(cfg, a, b))
    for q, _ in path:
        assert (q[0] - 90) / 60 == pytest.approx((q[1] - 75) / 10)
    approach, frames = prepare(cfg, a, [(b, 0.01), (a, 0.04)])
    assert approach and frames[0][0] == b and frames[0][1] >= 0.5


def test_clips_bound_by_name():
    cfg = load_config()
    q = cfg.rest_angles
    clips = {"A": [q], "B": [[120, *q[1:]]]}
    frames = compile_blocks(cfg, q, [("Nagranie", "B"), ("Nagranie", "A")], clips)
    assert max(p[0] for p, _ in frames) == 120 and frames[-1][0] == q
    with pytest.raises(ValueError):
        compile_blocks(cfg, q, [("Nagranie", "C")], clips)


@pytest.mark.parametrize("dt", [-1, float("nan"), float("inf")])
def test_bad_time(dt):
    cfg = load_config()
    with pytest.raises(ValueError):
        prepare(cfg, cfg.rest_angles, [(cfg.rest_angles, dt)])

"""Render real frames and check the depth-tested object IDs."""

import numpy as np
import pytest

from host.config import load_config

pytest.importorskip("moderngl")
from .renderer import MATERIAL, VIEWS, Camera, Renderer


@pytest.fixture
def renderer():
    r = Renderer()
    cfg = load_config()
    try:
        r.scene(cfg.rest_angles, cfg, dict(wires=True, equipment=True, zones=True, cloud=False), [])
        yield r
    finally:
        r.close()


def test_views():
    c = Camera()
    for name in VIEWS:
        c.set(name)
        assert np.allclose(c.basis() @ c.basis().T, np.eye(3))
        m, eye = c.matrix(640, 480)
        assert np.isfinite(m).all() and np.linalg.norm(eye) > 0
        assert abs(m[3, 3] - 1) < 1e-6 if c.ortho else m[3, 3] != 1


def test_id(renderer):
    r = renderer
    pixels = np.frombuffer(r.draw(640, 480), np.uint8).reshape(480, 640, 4)
    y, x = np.argwhere(pixels[:, :, 3] == r.names.index("ramie") + 1)[0]
    assert r.pick(x, 479 - y) == "ramie"
    assert r.draw(640, 480) != pixels.tobytes()
    assert r.pick(-1, 1) is None


def test_shadows(renderer):
    r = renderer
    first = r.draw(480, 360)
    r.shadows = False
    assert first != r.draw(480, 360)
    r.camera.set("Góra")
    assert len(r.draw(400, 200)) == 400 * 200 * 4
    assert len(MATERIAL) == 4


def test_explode(renderer):
    r = renderer
    r.explode = True
    cfg = load_config()
    r.scene(cfg.rest_angles, cfg, dict(wires=True, equipment=True, zones=True, cloud=False), [])
    assert len(r.labels) == 20
    assert len(r.names) == 20
    assert len(r.draw(480, 360)) == 480 * 360 * 4


def test_motion(renderer):
    cfg = load_config()
    r = renderer
    before = r.draw(400, 300)
    q = cfg.rest_angles.copy()
    q[0] += 30
    r.scene(q, cfg, dict(wires=False, equipment=False, zones=True, cloud=True), [])
    assert r.points > 0 and before != r.draw(400, 300)


@pytest.mark.parametrize("view", ["Perspektywa", "Góra"])
def test_surface(renderer, view):
    r = renderer
    r.camera.set(view)
    raw = np.frombuffer(r.draw(640, 480), np.uint8).reshape(480, 640, 4)
    coords = np.argwhere(raw[:, :, 3] == r.names.index("platforma") + 1)
    y, x = map(int, coords[len(coords) // 2])
    world = r.surface(x, 479 - y)
    assert abs(world[2]) < 0.15 or abs(world[2] + 3) < 0.15
    screen = r.vp @ np.append(world, 1.0)
    assert np.allclose((screen[:2] / screen[3] + 1) * [320, 240], [x + 0.5, y + 0.5])
    assert r.surface(-1, 5) is None


def test_analysis(renderer):
    r = renderer
    r.selected = "ramie"
    default = r.draw(640, 480)
    r.ao = False
    flat = r.draw(640, 480)
    assert flat != default and flat[3::4] == default[3::4]
    r.ghost = True
    ghost = r.draw(640, 480)
    assert ghost != flat and ghost[3::4] == flat[3::4]
    r.cut = (0.0, 0.0, 1.0, -125.0)
    cut = r.draw(640, 480)
    assert cut[3::4] != ghost[3::4]
    assert len(r.draw(250, 300)) == 250 * 300 * 4


def test_loads_and_section(renderer):
    from .planner import Planner

    cfg = load_config()
    r = renderer
    r.heat = True
    flags = dict(wires=False, equipment=False, zones=True, cloud=True)
    r.scene(cfg.rest_angles, cfg, flags, [])
    assert r.loads[0] == pytest.approx(Planner(cfg).load(cfg.rest_angles))
    full = r.points
    r.slice_z = 100
    r.scene(cfg.rest_angles, cfg, flags, [])
    assert 0 < r.points < full
    r.slice_z = 800
    r.scene(cfg.rest_angles, cfg, flags, [])
    assert r.points == 0

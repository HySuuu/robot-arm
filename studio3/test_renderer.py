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
    assert min(abs(world[2] - z) for z in (0, 7)) < 0.15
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


def test_resize_releases_every_gl_object(renderer):
    """Nazwy obiektów GL są używane ponownie, więc bez wycieku nie rosną."""
    seen = []
    for i in range(12):
        renderer.resize(64 + i, 48)
        seen.append(max(t.glo for t in renderer.targets) if i else 0)
    probe = [renderer.ctx.renderbuffer((8, 8)) for _ in range(1)]
    assert probe[0].glo <= 6, "wyciek buforów renderowania"
    assert max(seen[1:]) == seen[1]
    probe[0].release()


def test_close_twice_and_failed_setup(monkeypatch):
    from . import renderer as module

    r = Renderer()
    r.resize(40, 30)
    r.close()
    r.close()
    assert r.closed and not r.owned and not r.targets
    released = []
    real = module.gl.create_standalone_context

    def create(**kw):
        ctx = real(**kw)
        monkeypatch.setattr(ctx, "release", lambda: released.append(ctx), raising=False)
        return ctx

    monkeypatch.setattr(module.gl, "create_standalone_context", create)
    monkeypatch.setattr(module, "POST", "#version 330\nblad")
    with pytest.raises(module.gl.Error):
        Renderer()
    assert len(released) == 1


def test_closing_one_renderer_keeps_the_other():
    a, b = Renderer(), Renderer()
    a.close()
    with b.ctx:
        b.resize(32, 32)
        b.fbo.use()
        b.fbo.clear(1.0, 0.0, 0.0, 1.0)
        assert b.fbo.read(components=3)[:3] == b"\xff\x00\x00"
    b.close()


def test_gap_line(renderer):
    pytest.importorskip("fcl")
    r = renderer
    cfg = load_config()
    flags = dict(wires=True, equipment=True, zones=True, cloud=False)
    before = np.frombuffer(r.draw(420, 300), np.uint8).reshape(300, 420, 4)
    r.gaps = True
    r.scene(cfg.rest_angles, cfg, flags, [])
    after = np.frombuffer(r.draw(420, 300), np.uint8).reshape(300, 420, 4)
    assert r.gauge == 2 and r.gap.mm > 0
    changed = np.argwhere(np.abs(after[:, :, :3].astype(int) - before[:, :, :3]).max(2) > 40)
    # Zmiany obrazu leżą przy rzutach obu punktów pomiaru.
    ends = []
    for point in r.gap.points:
        v = r.vp @ np.append(point, 1)
        ends.append([(1 + v[1] / v[3]) * 150, (1 + v[0] / v[3]) * 210])
    a, b = np.array(ends)
    assert len(changed)
    t = np.clip((changed - a) @ (b - a) / max(1e-6, (b - a) @ (b - a)), 0, 1)
    assert np.linalg.norm(changed - a - t[:, None] * (b - a), axis=1).max() < 7
    r.selected = "chwytak_baza"
    r.scene(cfg.rest_angles, cfg, flags, [])
    assert "chwytak_baza" in r.gap.pair
    r.gaps = False
    r.scene(cfg.rest_angles, cfg, flags, [])
    assert r.gap is None and r.gauge == 0

import numpy as np
import pytest

from host.config import load_config
from host.simulation.assembly import assembly, draw_model, rotation
from host.simulation.collision import box_contacts, checkpoints, mesh_hits_box
from host.simulation.physics import Material, Transfer
from host.simulation.show import jenga, plan, release_early


@pytest.mark.parametrize("width", [25, 75])
def test_failure_modes(width):
    cfg = load_config()
    rows = jenga(cfg, width=width)
    for material in [Material(normal_n=0.1), Material(friction=0), Material(mass_kg=1)]:
        sim = Transfer(rows, cfg, width, material)
        start = sim.brick.center.copy()
        brick = sim.advance(9.4)
        assert brick.slipped and not brick.lifted and not brick.placed(125)
        np.testing.assert_allclose(brick.center, start)
    missed = Transfer(rows, cfg, width)
    missed.brick.center += missed.brick.axes[:, 1] * 2
    assert not missed.advance(9.4).lifted
    drop = Transfer(plan(release_early(rows), cfg), cfg, width)
    assert drop.advance(3.5).held
    heights = [drop.advance(i / 100).center[2] for i in range(351, 411)]
    assert any(7.5 < h < 49 for h in heights)
    brick = drop.advance(9.4)
    assert brick.dropped and not brick.placed(125) and brick.center[2] == 7.5
    assert rows[4][-1] == rows[3][-1]


def test_no_grasp_from_phase_or_height():
    cfg = load_config()
    rows = jenga(cfg)
    rows[2][2:5] = rows[0][2:5]
    assert not Transfer(rows, cfg, 25).advance(9.4).lifted
    rows = jenga(cfg)
    for row in rows:
        row[-1] = rows[0][-1]
    assert not Transfer(rows, cfg, 25).advance(9.4).held


def test_frame_rate_independence():
    cfg = load_config()
    rows = release_early(jenga(cfg))
    direct = Transfer(rows, cfg, 25)
    stepped = Transfer(rows, cfg, 25)
    for t in np.linspace(0, 4, 33):
        stepped.advance(t)
    np.testing.assert_allclose(direct.advance(4).center, stepped.brick.center)


def test_rotated_triangle_box():
    frame = rotation(2, 37)
    box = np.array([3, 5, 6]), frame, np.ones(3)
    tri = np.array([[[-3, 0, 0], [3, 0, 0], [0, 3, 0]]])
    assert mesh_hits_box(tri @ frame.T + box[0], box)
    # Pudełka osiowe zachodzą na siebie, sam trójkąt jest poza narożnikiem.
    outside = np.array([[[0.8, 2, 0], [2, 0.8, 0], [2, 2, 0]]])
    assert not mesh_hits_box(outside @ frame.T + box[0], box)


@pytest.mark.parametrize("width", [25, 75])
def test_contacts_and_render(width):
    cfg = load_config()
    rows = jenga(cfg, width=width)
    sim = Transfer(rows, cfg, width)
    brick = sim.advance(3.5)
    angles = rows[3][1:]
    parts = assembly(angles, cfg)[0]
    assert not box_contacts(parts, brick.box, pads=True)
    brick.center += brick.axes[:, 1] * 5
    _, pairs = draw_model(angles, cfg, prop=brick)
    assert ("szczeka_tylna", "klocek") in pairs


def test_checkpoints():
    cfg = load_config()
    rows = jenga(cfg)
    samples = list(checkpoints(rows))
    assert samples[0] == (0, rows[0][1:])
    assert samples[-1][0] == pytest.approx(9.4)
    assert samples[-1][1] == pytest.approx(rows[-1][1:])
    assert np.abs(np.diff([angles for _, angles in samples], axis=0)).max() <= 3.00001


@pytest.mark.parametrize("trial, expected", [(0, "Odłożono"), (1, "Poślizg"), (2, "Upuszczony")])
def test_panel_trials(monkeypatch, trial, expected):
    from unittest.mock import Mock

    from host.simulation.show import Stats
    from host.ui.show_panel import ShowPanel

    panel = ShowPanel.__new__(ShowPanel)
    app = panel.app = Mock()
    app.cfg = load_config()
    app.live.session = None
    panel.panel = app.tabs.select.return_value = "show"
    app.values = [Mock() for _ in range(6)]
    app.has_warning = False
    app.trail = []
    app.record.side_effect = lambda: app.trail.append(np.zeros(3))
    panel.timer = panel.rows = None
    panel.info = Mock()
    panel.stats = Stats()
    panel.trial = Mock()
    panel.trial.current.return_value = trial
    clock = iter(range(60))
    monkeypatch.setattr("host.ui.show_panel.monotonic", lambda: next(clock))
    panel.start(25)
    for _ in range(50):
        if panel.timer is None:
            break
        panel.tick()
    assert panel.stats.runs == 1
    assert expected in panel.info.set.call_args.args[0]

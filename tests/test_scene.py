import numpy as np
import pytest

from host.config import load_config
from host.main import run_replay
from host.simulation.scene import geometry, render
from host.studio import DEMO, sequence


def test_geometry():
    cfg = load_config()
    a = list(cfg.rest_angles)
    p, e, _ = geometry(a, cfg)
    assert np.linalg.norm(p[2] - p[1]) == pytest.approx(cfg.kinematics.l1_mm)
    assert np.linalg.norm(e[0] - e[1]) == pytest.approx(cfg.gripper.w_center)
    a[0] = 180
    q, _, _ = geometry(a, cfg)
    np.testing.assert_allclose(q[:, 1], p[:, 0], atol=1e-8)
    a[4] = 180
    r, f, _ = geometry(a, cfg)
    np.testing.assert_allclose(q, r)
    assert np.dot(f[0] - f[1], [1, 0, 0]) == pytest.approx(0)
    a[5] = 9
    _, f, _ = geometry(a, cfg)
    assert np.linalg.norm(f[0] - f[1]) < cfg.gripper.w_center
    assert render(a, cfg, trail=[p[-1], q[-1]]).shape == (640, 860, 3)


@pytest.mark.parametrize("ik", [False, True])
def test_demo(ik):
    cfg = load_config()
    expected = run_replay(DEMO, cfg, dry_run=True, no_gui=True, use_ik=ik)
    np.testing.assert_allclose([x[0] for x in sequence(DEMO, cfg, ik)], [x.angles for x in expected])


def test_time(tmp_path):
    path = tmp_path / "test.npz"
    np.savez(path, frames=np.load(DEMO)[:3], times=[0, 0.12, 0.87], gaps=[False, False, True])
    frames = list(sequence(path, load_config(), False))
    assert [f[1] for f in frames[:2]] == pytest.approx([0.12, 0.75])

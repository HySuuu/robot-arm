import numpy as np

from host.config import load_config
from host.simulation.assembly import assembly, draw_model
from host.simulation.hardware_view import hardware


def test_accessories():
    cfg = load_config()
    parts, _, _ = assembly(cfg.rest_angles, cfg)
    bare = hardware(parts.frames, False)
    assert np.allclose(np.ptp(bare["platforma"][0].reshape(-1, 3), axis=0), [340, 340, 3])
    assert "chwytak_kabel" not in bare
    for i in range(6):
        assert f"servo{i}_wal" in bare
    view, warnings = draw_model(cfg.rest_angles, cfg, focus=True)
    plain, original = draw_model(cfg.rest_angles, cfg, equipment=False)
    assert warnings == original
    assert view.shape == plain.shape and not np.array_equal(view, plain)


def test_wrist_connection():
    cfg = load_config()
    for angles in [cfg.rest_angles, [60, 75, 90, 105, 130, 140], [120, 90, 75, 100, 45, 50]]:
        parts, _, _ = assembly(angles, cfg)
        wrist, axes = parts.frames[1][2]
        model = hardware(parts.frames)
        shaft = (model["servo4_wal"][0].reshape(-1, 3) - wrist) @ axes
        assert shaft[:, 0].min() < 60 < shaft[:, 0].max()
        assert np.linalg.norm(shaft[:, 1:], axis=1).max() < 2.401
        assert np.isfinite(model["chwytak_kabel"][0]).all()

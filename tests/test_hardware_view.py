import numpy as np

from host.config import load_config
from host.simulation.assembly import assembly, draw_model
from host.simulation.hardware_view import hardware


def test_accessories():
    cfg = load_config()
    parts, _, _ = assembly(cfg.rest_angles, cfg)
    bare = hardware(parts.frames, False)
    assert np.allclose(np.ptp(bare["platforma"][0].reshape(-1, 3), axis=0), [340, 340, 7])
    assert not any(key.startswith("profil_") for key in bare)
    assert bare["platforma"][0].reshape(-1, 3)[:, 2].max() == 7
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


def test_plate_matches_enclosure_and_dxf():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "hardware"
    cfg = load_config()
    parts, _, _ = assembly(cfg.rest_angles, cfg)
    model = hardware(parts.frames, False)
    vertices = np.fromfile(
        root / "stl/podstawa_dol.stl",
        dtype=[("normal", "<3f"), ("v", "<9f"), ("attr", "<u2")],
        offset=84,
    )["v"].reshape(-1, 3)
    # Read POINT entities without adding a CAD dependency to the simulator.
    data = (root / "production/RA-P02-A.dxf").read_text().splitlines()
    points = set()
    for i in range(0, len(data), 2):
        if data[i].strip() == "0" and data[i + 1] == "POINT":
            entity = {}
            for j in range(i + 2, len(data), 2):
                key = data[j].strip()
                if key == "0":
                    break
                entity[key] = data[j + 1]
            assert entity["8"] == "TAP_M4x0.7_THRU_CENTERS"
            points.add((float(entity["10"]), float(entity["20"])))
    assert points == {(215, 225), (215, 115), (125, 115), (150, 225)}
    for index in range(4):
        screw = model[f"M4_{index}"][0].reshape(-1, 3)
        x, y = (screw.max(axis=0) + screw.min(axis=0))[:2] / 2
        assert (170 + x, 170 + y) in points
        assert np.isclose(screw[:, 2].min(), 0.8)
        r = np.linalg.norm(vertices[:, :2] - [x, y], axis=1)
        assert np.isclose(r.min(), 2.25)
        assert set(vertices[r < 2.26, 2]) == {0, 3}

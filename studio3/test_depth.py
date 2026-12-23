"""Zapis RGB-D, łączenie według czasu, blat i przeszkody. Obrazy rysuje tools/depth_scene.py."""

import json

import cv2
from hypothesis import given, settings
from hypothesis import strategies as st
import numpy as np
import pytest

from host.config import load_config
from host.simulation.workbench import read_scene
from tools import depth_report as tool
from tools import depth_scene as drawn

from . import cloud
from .checker import CollisionError
from .depth import Frame, Recording, Rig, Sensor, Sync, listing, save
from .planner import Planner

POSE = drawn.look_down(tilt=(3, -2))


@pytest.fixture(scope="module")
def shots():
    rig = drawn.rig()
    return [(o, Frame(*drawn.shoot(rig, POSE, o, seed=n), rig)) for n, o in enumerate(drawn.example(3))]


def small(depth, color=None):
    """Mała klatka do testów filtra i formatu."""
    h, w = depth.shape
    lens = Sensor((w, h), [[50, 0, w / 2], [0, 50, h / 2], [0, 0, 1]], np.zeros(5))
    return Frame(np.zeros((h, w, 3), np.uint8) if color is None else color, depth, Rig(lens, lens))


def test_frame_rejects_wrong_data():
    good = np.full((20, 30), 500.0)
    assert small(good).depth.dtype == np.float32
    for depth in (np.where(good > 0, np.nan, 0), -good):
        with pytest.raises(ValueError):
            small(depth)
    with pytest.raises(ValueError, match="Głębia"):
        Frame(np.zeros((20, 30, 3), np.uint8), good[:10], small(good).rig)
    with pytest.raises(ValueError, match="Obraz"):
        Frame(np.zeros((20, 31, 3), np.uint8), good, small(good).rig)
    for change in (dict(matrix=np.zeros((3, 3))), dict(distortion=[1]), dict(size=(0, 4))):
        with pytest.raises(ValueError):
            Sensor(**{**dict(size=(4, 4), matrix=np.eye(3), distortion=np.zeros(5)), **change})
    lens = small(good).rig.color
    with pytest.raises(ValueError, match="4 × 4"):
        Rig(lens, lens, np.diag([2.0, 1, 1, 1]))


def feed(colors, depths, limit=20):
    sync, pairs = Sync(limit), []
    for time, kind in sorted([(t, "color") for t in colors] + [(t, "depth") for t in depths]):
        pairs += sync.add(kind, time, None)
    return [(a[0], b[0]) for a, b in pairs + sync.finish()], sync


def test_sync_takes_nearest_frame():
    pairs, sync = feed([1.0, 1.1, 1.2], [0.985, 1.004, 1.09, 1.15, 1.26])
    assert pairs == [(1.0, 1.004), (1.1, 1.09)]
    assert sync.dropped == dict(color=1, depth=3)
    with pytest.raises(ValueError, match="rosnąć"):
        sync.add("color", 1.0, None)


def test_sync_when_one_stream_stops():
    sync = Sync(size=5)
    for i in range(100):
        assert sync.add("color", i / 30, None) == []
    assert len(sync.queues["color"]) == 5 and sync.dropped["color"] == 95


@settings(max_examples=150, deadline=None)
@given(
    st.lists(st.integers(0, 400), min_size=1, max_size=12, unique=True),
    st.lists(st.integers(0, 400), min_size=1, max_size=12, unique=True),
)
def test_sync_properties(colors, depths):
    """Pary mieszczą się w limicie, są w kolejności, a każda klatka jest użyta raz albo policzona."""
    a, b = ([t / 1000 for t in sorted(s)] for s in (colors, depths))
    pairs, sync = feed(a, b)
    assert all(abs(x - y) <= 0.0200001 for x, y in pairs)
    for side, times in enumerate((a, b)):
        used = [p[side] for p in pairs]
        assert used == sorted(set(used)) and set(used) <= set(times)
    assert sync.dropped == dict(color=len(a) - len(pairs), depth=len(b) - len(pairs))
    # Gdy cokolwiek mieści się w limicie, powstaje co najmniej jedna para.
    assert pairs or min(abs(x - y) for x in a for y in b) > 0.0199


def test_recording_round_trip(tmp_path):
    rig = drawn.rig()
    color = np.random.default_rng(0).integers(0, 255, (720, 1280, 3), np.uint8)
    depth = np.linspace(0, 1500, 640 * 360).reshape(360, 640)
    save(tmp_path / "żółty", rig, [(1.0, color)], [(1.005, depth), (1.5, depth)])
    record = Recording(tmp_path / "żółty")
    (frame,) = record
    assert (frame.color == color).all() and np.abs(frame.depth - depth).max() <= 0.051
    assert frame.gap_ms == pytest.approx(5) and record.dropped == dict(color=0, depth=1)
    assert np.allclose(record.rig.depth_to_color, rig.depth_to_color)
    assert not list(Recording(tmp_path / "żółty", limit_ms=1))
    with pytest.raises(ValueError, match="pusty"):
        save(tmp_path / "żółty", rig, [], [])


def test_damaged_recordings(tmp_path):
    folder, rig = tmp_path / "a", drawn.rig()
    save(folder, rig, [(1.0, np.zeros((720, 1280, 3), np.uint8))], [(1.0, np.ones((360, 640)))])
    path = folder / "lista.txt"
    for text in ("1.0 ../b.png", "1.0 /etc/b.png", "1.0 C:\\b.png", "x a.png", "1.0", "2 a.png\n1 b.png"):
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError):
            listing(path)
    cv2.imwrite(str(folder / "depth/00000.png"), np.zeros((360, 640), np.uint8))
    with pytest.raises(ValueError, match="16 bitów"):
        list(Recording(folder))
    (folder / "depth/00000.png").unlink()
    with pytest.raises(ValueError, match="odczytać"):
        list(Recording(folder))
    info = json.loads((folder / "kamera.json").read_text(encoding="utf-8"))
    for change in (dict(version=2), dict(mm_per_unit=0), dict(color={}), dict(depth_to_color=[[1]])):
        (folder / "kamera.json").write_text(json.dumps({**info, **change}), encoding="utf-8")
        with pytest.raises(ValueError):
            Recording(folder)


def test_points_in_robot_frame(shots):
    """Punkty z głębi przesuniętej względem koloru trafiają w narysowaną scenę."""
    objects, frame = shots[0]
    rig = frame.rig
    exact = drawn.cast(rig.depth, POSE @ rig.depth_to_color, objects)
    clean = Frame(frame.color, exact[0], rig)
    assert np.allclose(cloud.robot_points(clean, POSE), exact[2].reshape(-1, 3), atol=0.02)
    found = cloud.camera_pose(frame)
    assert np.linalg.norm(found[:3, 3] - POSE[:3, 3]) < 5
    assert np.allclose(found[:3, :3], POSE[:3, :3], atol=0.01)


def test_lens_distortion_is_removed():
    lens = Sensor((640, 480), [[500, 0, 320], [0, 500, 240], [0, 0, 1]], [0.1, -0.05, 0.001, 0.002, 0])
    place = np.array([[120.0, -80.0, 900.0], [-200.0, 150.0, 900.0]])
    pixels = cv2.projectPoints(place, np.zeros(3), np.zeros(3), lens.matrix, lens.distortion)[0]
    assert np.allclose(cloud.rays(lens, pixels) * 900, place, atol=0.05)


def test_filter_reasons():
    depth = np.full((60, 80), 800.0)
    depth[:, 40:] = 700
    depth[5, 5] = 0
    depth[20:30, 10:12] = 3000
    depth[40:44, 60:64] = 640
    good, reasons = cloud.reliable(small(depth).depth)
    assert reasons["brak pomiaru"] == 1 and reasons["poza zakresem"] == 20
    assert not good[:, 39:41].any() and not good[40:44, 60:64].any()
    assert reasons["drobna plama"] == 4  # środek plamy 4 × 4, jej brzeg to krawędź
    assert good[4, 5] and good[50, 20] and good[50, 60]
    assert good.sum() + sum(reasons.values()) == depth.size


def test_table_is_separated(shots):
    objects, frame = shots[2]
    points = cloud.robot_points(frame, POSE, cloud.reliable(frame.depth)[0])
    # Błędne położenie kamery przechyla cały obraz.
    turn = cv2.Rodrigues(np.radians([2.0, -1.0, 0.0]))[0]
    table = cloud.find_table(points @ turn.T + [0, 0, 6])
    assert table.tilt_deg == pytest.approx(np.degrees(np.arccos(turn[2, 2])), abs=0.1)
    flat = table.level(points @ turn.T + [0, 0, 6])
    assert np.allclose(flat[:, 2], points[:, 2], atol=1.5)
    assert np.allclose(table.height(points @ turn.T + [0, 0, 6]), flat[:, 2])
    with pytest.raises(ValueError, match="blatu"):
        cloud.find_table(points[:, [2, 1, 0]])
    with pytest.raises(ValueError, match="Za mało"):
        cloud.find_table(points[:100])


@pytest.mark.parametrize("oriented", [True, False])
def test_obstacles_cover_objects(shots, oriented):
    for objects, frame in shots:
        scene = cloud.read(frame, oriented=oriented)
        assert not scene.warnings()
        places = {(o.x, o.y) for o in objects}
        assert len(scene.obstacles) == len(places)  # stos jest jedną przeszkodą
        for o in objects:
            corners = drawn.corners(o)
            inside = [
                (np.abs((corners - center) @ axes) <= half + 0.01).all()
                for center, axes, half in (b.box for b in scene.obstacles)
            ]
            assert any(inside), o
        assert oriented or all(b.yaw == 0 for b in scene.obstacles)


def test_planner_sees_obstacles(shots):
    objects, frame = shots[0]
    cfg = load_config()
    a, b, over = [235, -175, 2], [235, -15, 2], [235, -95, 2]  # po obu stronach klocka
    free = Planner(cfg)
    ends = free.ik(a), free.ik(b)
    middle = free.ik(over)
    free.path([a, over, b])
    seen = Planner(cfg, cloud.read(frame).obstacles, margin=0)
    assert seen.free(tuple(ends[0])) and seen.free(tuple(ends[1])) and not seen.free(tuple(middle))
    with pytest.raises(CollisionError):
        seen.path([a, over, b])


def test_hidden_table_is_reported(shots):
    _, frame = shots[0]
    depth = frame.depth.copy()
    # Lustrzany przedmiot nie daje pomiaru i nie może zniknąć bez ostrzeżenia.
    depth[60:110, 300:350] = 0
    scene = cloud.read(Frame(frame.color, depth, frame.rig))
    assert scene.unseen_cm2 > 40 and "nie widzi" in scene.warnings()[0]


def test_compare_and_scene(tmp_path, capsys):
    tool.main(["example", str(tmp_path / "zapis")])
    frames = tool.compare(tmp_path / "zapis", tmp_path / "raport")
    assert len(frames) == 6
    flat, joined, alone = (tool.score(frames, tool.METHODS[i], tool.BLOCK) for i in (0, 2, 3))
    assert joined["xy"] < 0.6 * flat["xy"] and joined["wysokosc"] < 1
    assert alone["wykryte"] == alone["prawda"] == 18 and alone["nadmiar"] == 0
    dark = tool.score(frames, tool.METHODS[3], tool.OTHER)
    assert dark["wykryte"] == 6 and tool.score(frames, tool.METHODS[0], tool.OTHER)["wykryte"] == 0
    text = (tmp_path / "raport/raport.md").read_text(encoding="utf-8")
    assert "do 6,0 ms" in text and "6 map głębi" in text
    path = tmp_path / "scena.json"
    tool.main(["scene", str(tmp_path / "zapis"), str(path)])
    assert len(read_scene(path)) == 4 and "Przeszkody: 4" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        tool.main(["scene", str(tmp_path / "zapis"), str(path)])
    sheet = tmp_path / "zapis/prawda.csv"
    sheet.write_text(sheet.read_text(encoding="utf-8").replace("klocek", "kot"), encoding="utf-8")
    with pytest.raises(SystemExit):
        tool.main(["compare", str(tmp_path / "zapis"), str(tmp_path / "raport2")])

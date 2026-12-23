"""Scena 3D: wskazywanie, osie, kolizje, przekrój, układanie obiektów, skala STL i szablony."""

from dataclasses import replace
import json
import struct

import numpy as np
import pytest

from host import stand
from host.config import load_config
from host.simulation.assembly import STL, assembly, placement
from host.simulation.workbench import SHAPES, Obstacle, record, scene_json
from tools import stl_scale as command

from .arrange import (
    cast,
    flat_ray,
    footprint,
    members,
    move,
    on_level,
    ray,
    regroup,
    settle,
    snap,
    support,
    ungroup,
)
from .stations import Station, built_in, dumps, find, read, save
from .stl_scale import check, load

CFG = load_config()
BOX = Obstacle(SHAPES[0], 300, 0, 0, 40, 20, 30, 0)
FLAGS = dict(wires=True, equipment=True, zones=True, cloud=False)


# Promień


def test_cast_returns_nearest():
    meshes = {"bliski": BOX.mesh(), "daleki": replace(BOX, z=100).mesh()}
    down = np.array([0, 0, -1.0])
    name, point, inside = cast(meshes, np.array([305.0, 4, 500]), down)
    assert name == "daleki" and point == pytest.approx([305, 4, 130])
    # Przekrój odrzuca wszystko powyżej Z = 50.
    name, point, inside = cast(meshes, np.array([305.0, 4, 500]), down, cut=(0, 0, 1, -50))
    assert name == "bliski" and point[2] == pytest.approx(30) and not inside
    name, point, inside = cast(meshes, np.array([305.0, 4, 500]), down, cut=(0, 0, 1, -20))
    assert name == "bliski" and point[2] == pytest.approx(0) and inside  # cięcie przez środek bryły
    assert cast(meshes, np.array([400.0, 4, 500]), down) is None
    assert cast(meshes, np.array([305.0, 4, -5]), down) is None  # za plecami
    assert cast({}, np.zeros(3), down) is None


def test_on_level():
    assert on_level(np.array([0, 0, 100.0]), np.array([0.6, 0, -0.8]), 20) == pytest.approx([60, 0, 20])
    assert on_level(np.array([0, 0, 100.0]), np.array([1.0, 0, 0]), 20) is None
    assert on_level(np.array([0, 0, 100.0]), np.array([0, 0, 1.0]), 20) is None


def test_flat_ray_goes_through_projected_point():
    parts, tip, _ = assembly(CFG.rest_angles, CFG)
    m = placement(parts, 35, 24, 1.2).astype(float)
    x, y, _ = m[:, :3] @ tip + m[:, 3]
    origin, way = flat_ray(m, x, y)
    assert np.linalg.norm(np.cross(tip - origin, way)) < 0.01 and way[2] < 0


@pytest.fixture
def renderer():
    pytest.importorskip("moderngl")
    from .renderer import Renderer

    r = Renderer()
    yield r
    r.close()


@pytest.mark.parametrize("view", ["Perspektywa", "Izometria", "Bok"])
@pytest.mark.parametrize("cut", [None, (0.0, 1.0, 0.0, 0.0)])
def test_ray_and_opengl_pick_the_same_part(renderer, view, cut):
    """Dwie niezależne metody wskazują tę samą część i ten sam punkt."""
    from host.simulation.assembly import hardware, spring_meshes

    r = renderer
    r.camera.set(view)
    r.camera.span = 480
    r.scene(CFG.rest_angles, CFG, FLAGS, [BOX])
    if cut:
        r.cut = cut
    r.draw(600, 450)
    parts, _, _ = assembly(CFG.rest_angles, CFG)
    extra = {**hardware(parts.frames, True), **spring_meshes(parts.frames)}
    meshes = {**parts, **{k: v[0] for k, v in extra.items()}, "Obiekt 1": BOX.mesh()}
    hits = same = 0
    for x in range(8, 600, 23):
        for y in range(8, 450, 23):
            found = cast(meshes, *ray(r.vp, x + 0.5, y + 0.5, 600, 450), cut)
            name = r.at(x, y)
            if name is None and found is None:
                continue
            hits += 1
            same += found is not None and found[0] == name
    assert hits > 25 and same >= 0.97 * hits  # różnice tylko na krawędziach części


# Przekrój, osie i kolizje


def test_cap_lies_on_section_plane(renderer):
    """Przecięty materiał ma punkty na płaszczyźnie, więc linijka mierzy przekrój, a nie tylną ścianę."""
    r = renderer
    r.camera.az, r.camera.el = 90, 20  # patrzymy od strony odciętej połowy, Y > 0
    for ortho in (False, True):
        r.camera.ortho = ortho
        r.scene(CFG.rest_angles, CFG, dict(FLAGS, equipment=False), [BOX])
        r.cut = (0.0, 1.0, 0.0, 0.0)
        r.draw(800, 600)
        v = r.vp @ [300, 0, 12, 1]
        x, y = int((1 + v[0] / v[3]) * 400), int((1 - v[1] / v[3]) * 300)
        assert r.at(x, y) == "Obiekt 1"
        assert r.surface(x, y)[1] == pytest.approx(0, abs=0.1)
        r.cut = (0.0, 0.0, 0.0, -1.0)
        r.draw(800, 600)
        assert r.surface(x, y)[1] > 5


def test_section_shows_hollow_inside(renderer):
    """W pustej podstawie widać wnętrze, a nie zamalowany kontur."""
    r = renderer
    r.camera.az, r.camera.el = -90, 10
    r.scene(CFG.rest_angles, CFG, FLAGS, [])
    r.cut = (0.0, -1.0, 0.0, 0.0)
    raw = np.frombuffer(r.draw(900, 700), np.uint8).reshape(700, 900, 4)[::-1]
    seen = {r.names[i - 1] for i in np.unique(raw[:, :, 3]) if i}
    assert {"podstawa_dol", "servo0_MG946R"} <= seen
    r.cut = (0.0, 0.0, 0.0, -1.0)
    raw = np.frombuffer(r.draw(900, 700), np.uint8).reshape(700, 900, 4)
    assert r.names.index("servo0_MG946R") + 1 not in np.unique(raw[:, :, 3])


def test_local_axes(renderer):
    from .arrange import local_frame
    from .cad import angles

    q = list(CFG.rest_angles)
    q[0] = 120
    parts, _, _ = assembly(q, CFG)
    center, axes = local_frame("ramie", parts, [])
    assert center == pytest.approx(parts.bounds["ramie"][0]) and np.linalg.det(axes) == pytest.approx(1)
    way = parts.frames[1][1][0] - parts.frames[1][0][0]  # od barku do łokcia
    assert axes[:, 0] @ way / np.linalg.norm(way) == pytest.approx(1)
    turned = replace(BOX, yaw=30)
    assert angles(local_frame("Obiekt 1", parts, [turned])[1]) == pytest.approx([0, 0, 30])
    assert local_frame("servo0_MG946R", parts, []) is None and local_frame(None, parts, []) is None
    r = renderer
    r.triad = True
    r.scene(q, CFG, FLAGS, [])
    assert r.gauge == 0
    r.selected = "ramie"
    r.scene(q, CFG, FLAGS, [])
    assert r.gauge == 6 and r.origin is not None


def test_both_parts_of_collision_are_red(renderer):
    _, tip, _ = assembly(CFG.rest_angles, CFG)
    hit = Obstacle(SHAPES[0], float(tip[0]) - 40, 0, 0, 40, 40, 200, 0)
    renderer.scene(CFG.rest_angles, CFG, FLAGS, [BOX, hit])
    r = renderer
    assert "Obiekt 2" in r.red and "Obiekt 1" not in r.red
    assert r.red & {"chwytak_baza", "nadgarstek", "adapter_Jenga", "przedramie"}
    assert r.red <= set(r.names)  # każda nazwa istnieje na scenie
    assert "Obiekt 2" in r.warning
    r.scene(CFG.rest_angles, CFG, dict(FLAGS, zones=False), [BOX, hit])
    assert not r.red and r.warning


def test_wire_collision_is_red(renderer):
    parts, _, _ = assembly(CFG.rest_angles, CFG)
    from host.simulation.assembly import hardware

    x, y, z = hardware(parts.frames, True)["wiazka0"][0].reshape(-1, 3)[260]
    small = Obstacle(SHAPES[0], float(x), float(y), max(0.0, float(z) - 3), 6, 6, 6, 0)
    renderer.scene(CFG.rest_angles, CFG, FLAGS, [small])
    assert "wiazka0" in renderer.red and "Obiekt 1" in renderer.red


# Układanie i grupy


def test_support():
    top = replace(BOX, x=310)
    assert support(top, []) == 0
    assert support(top, [BOX]) == 30
    assert support(replace(BOX, x=340), [BOX]) == 0  # same boki się stykają
    assert support(replace(BOX, x=stand.HALF), []) == stand.THICK  # częściowo na płycie podstawy
    round_ = Obstacle(SHAPES[1], 300, 0, 0, 40, 40, 10, 0)
    corner = Obstacle(SHAPES[0], 318, 18, 0, 6, 6, 5, 0)
    assert support(corner, [round_]) == 0  # w narożniku prostokąta opisanego, ale obok walca
    assert footprint(replace(BOX, yaw=90)).max(0) == pytest.approx([310, 20])


def test_settle_puts_on_table_and_on_stack():
    floating = replace(BOX, z=57.3)
    assert settle([floating], [0])[0].z == 0
    assert settle([BOX, replace(floating, x=305)], [1])[1].z == 30
    sunk = replace(BOX, z=3)
    assert settle([sunk], [0])[0].z == 0
    assert settle([BOX], []) == [BOX]


def test_group_moves_as_one_body():
    base = replace(BOX, group=2)
    lid = replace(BOX, x=305, z=30, group=2)
    free = replace(BOX, y=100)
    items = [base, free, lid]
    assert members(items, 0) == [0, 2] and members(items, 1) == [1]
    moved = settle(move(items, [0, 2], dy=100), [0, 2])
    assert moved[1] == free
    assert moved[0].z == 30 and moved[2].z == 60  # cała grupa staje na wolnym klocku
    turned = move(items, [0, 2], turn=90)
    a = np.array([lid.x - base.x, lid.y - base.y])
    b = np.array([turned[2].x - turned[0].x, turned[2].y - turned[0].y])
    assert b == pytest.approx([-a[1], a[0]]) and turned[0].yaw == turned[2].yaw == 90
    assert move(items, [0, 2], turn=360)[2].x == pytest.approx(305)


def test_regroup():
    items = [replace(BOX, y=y) for y in (0, 40, 80, 120)]
    one = regroup(items, [0, 1])
    two = regroup(one, [2, 3])
    assert [o.group for o in two] == [1, 1, 2, 2]
    assert len({o.group for o in regroup(two, [1, 2])}) == 1  # łączy całe grupy
    assert [o.group for o in ungroup(two, [0])] == [0, 0, 2, 2]
    with pytest.raises(ValueError):
        regroup(items, [1])


def test_group_field_and_old_files(tmp_path):
    from host.simulation.workbench import read_scene

    assert "group" not in record(BOX) and record(replace(BOX, group=3))["group"] == 3
    path = tmp_path / "scena.json"
    path.write_text(scene_json([BOX, replace(BOX, group=1)]), encoding="utf-8")
    assert read_scene(path) == [BOX, replace(BOX, group=1)]
    for bad in (-1, 100, 1.0, True, "1"):
        with pytest.raises(ValueError):
            replace(BOX, group=bad)


def test_snap():
    assert snap(12.4, 5) == 10 and snap(12.4, 1) == 12 and snap(12.4, 0) == 12.4


# Skala STL


def write_stl(path, tri):
    rows = b"".join(struct.pack("<12fH", 0, 0, 0, *t.ravel(), 0) for t in np.asarray(tri, "<f4"))
    path.write_bytes(bytes(80) + struct.pack("<I", len(tri)) + rows)


@pytest.mark.parametrize("factor,unit", [(25.4, "cale"), (10, "centymetry"), (1000, "metry")])
def test_wrong_unit_is_recognised(tmp_path, factor, unit):
    path = tmp_path / "ramie (1).stl"  # nazwa po ponownym pobraniu
    write_stl(path, load(STL / "ramie.stl") / factor)
    before = path.read_bytes()
    found = check(path)
    assert not found.ok and unit in found.warning and found.factor == pytest.approx(factor, rel=1e-3)
    assert path.read_bytes() == before


def test_rotated_part_and_other_shape(tmp_path):
    path = tmp_path / "czop.stl"
    write_stl(path, load(STL / "czop.stl")[:, :, [2, 0, 1]])
    assert check(path).ok
    write_stl(path, load(STL / "czop.stl") * [1, 1, 2])
    assert "proporcje" in check(path).warning
    write_stl(path, load(STL / "czop.stl") * 1.1)
    assert "inną wielkość" in check(path).warning


def test_unknown_part(tmp_path):
    path = tmp_path / "nowa.stl"
    write_stl(path, BOX.mesh())
    assert check(path).ok
    write_stl(path, BOX.mesh() / 1000)
    assert "metry" in check(path).warning
    write_stl(path, BOX.mesh() * 1000)
    assert "mikrometry" in check(path).warning
    write_stl(path, BOX.mesh() * 0)
    assert "zerowy" in check(path).warning


def test_text_and_damaged_stl(tmp_path):
    path = tmp_path / "tekst.stl"
    lines = ["solid a"]
    for t in BOX.mesh():
        lines += ["facet normal 0 0 0", "outer loop", *("vertex " + " ".join(map(str, p)) for p in t)]
        lines += ["endloop", "endfacet"]
    path.write_text("\n".join([*lines, "endsolid a"]))
    assert check(path).size == pytest.approx((40, 20, 30))
    for raw in (b"", b"solid a\nvertex 1 2\nendsolid", b"solid pusty", bytes(200)):
        path.write_bytes(raw)
        with pytest.raises(ValueError):
            check(path)


def test_repository_parts_and_command(tmp_path, capsys):
    command.main([str(STL / "*.stl")])
    assert capsys.readouterr().out.count("Skala poprawna") == len(list(STL.glob("*.stl")))
    write_stl(tmp_path / "ramie.stl", load(STL / "ramie.stl") / 10)
    with pytest.raises(SystemExit) as error:
        command.main([str(tmp_path / "ramie.stl")])
    assert error.value.code == 1


# Szablony


def test_built_in_stations_are_usable():
    from .checker import CollisionChecker

    for station in built_in(CFG):
        assert CollisionChecker(CFG, [o.box for o in station.objects]).pose(CFG.rest_angles) is None, station.name
        for i, item in enumerate(station.objects):
            others = [o for j, o in enumerate(station.objects) if j != i and o.z < item.z]
            assert support(item, others) == pytest.approx(item.z), station.name


def test_station_file(tmp_path):
    path = tmp_path / "a.stanowisko.json"
    station = Station("Lekcja", "opis", (BOX, replace(BOX, y=60, group=1)), tuple(CFG.rest_angles))
    save(path, station)
    assert read(path, CFG) == station and find(str(path), CFG) == station
    assert find("mata", CFG).name == "Mata i pojemniki"
    with pytest.raises(ValueError, match="Dostępne"):
        find("brak takiego", CFG)
    good = json.loads(dumps(station))
    for change in (
        dict(version=2), dict(format="x"), dict(name=""), dict(name=5), dict(objects=[{}]), dict(objects=None),
        dict(pose=[1]), dict(pose=[900] * 6), dict(extra=1), dict(objects=[record(BOX)] * 25),
    ):  # fmt: skip
        path.write_text(json.dumps(good | change), encoding="utf-8")
        with pytest.raises(ValueError):
            read(path, CFG)
    path.write_text("[" * 100000)
    with pytest.raises(ValueError):
        read(path, CFG)


# Okno


def click(window, spot, *steps, shift=False):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    keys = Qt.ShiftModifier if shift else Qt.NoModifier

    def send(kind, pos, button, buttons):
        point = QPointF(*pos)
        getattr(window.view, kind[0])(QMouseEvent(kind[1], point, point, button, buttons, keys))

    send(("mousePressEvent", QEvent.MouseButtonPress), spot, Qt.LeftButton, Qt.LeftButton)
    for pos in steps:
        send(("mouseMoveEvent", QEvent.MouseMove), pos, Qt.NoButton, Qt.LeftButton)
    send(("mouseReleaseEvent", QEvent.MouseButtonRelease), steps[-1] if steps else spot, Qt.LeftButton, Qt.NoButton)


def on_screen(window, point):
    """Punkt robota w pikselach podglądu."""
    view = window.view
    if window.cad.active:
        v = window.cad.r.vp @ np.append(point, 1)
        return (1 + v[0] / v[3]) * view.width() / 2, (1 - v[1] / v[3]) * view.height() / 2
    m = view.solid[1].astype(float)
    x, y, _ = m[:, :3] @ point + m[:, 3]
    size = view.pixmap().deviceIndependentSize()
    k = size.width() / 860
    return x * k + (view.width() - size.width()) / 2, y * k + (view.height() - size.height()) / 2


@pytest.mark.parametrize("cpu", [False, True])
def test_mouse_moves_object(window, app, cpu):
    pytest.importorskip("PySide6")
    if cpu:
        window.cad.cpu.setChecked(True)
    window.objects = [replace(BOX, y=-100), Obstacle(SHAPES[0], 300, 60, 0, 60, 60, 25, 0)]
    window.commands["camera.Izometria"].trigger()
    window.draw()
    if not cpu and not window.cad.active:
        pytest.skip(window.cad.error)
    start = np.array([300.0, -100, 30])
    a, b = on_screen(window, start), on_screen(window, [300, -40, 30])
    camera = window.view.az, window.view.el
    click(window, a)
    assert window.cad.selected == "Obiekt 1" and window.objects[0].y == -100
    window.arranger.mouse.setChecked(True)
    count = window.history.count()
    click(window, a, b)
    assert window.objects[0].y == pytest.approx(-40, abs=2) and window.objects[0].z == 0
    assert window.objects[0].x == pytest.approx(300, abs=2)
    assert (window.view.az, window.view.el) == camera and window.history.count() == count + 1
    window.history.undo()
    assert window.objects[0].y == -100
    window.draw()
    click(window, a, b, on_screen(window, [300, 60, 30]), shift=True)
    assert (window.objects[0].x, window.objects[0].y, window.objects[0].z) == (300, 60, 25)  # na drugim obiekcie


def test_drag_beside_object_turns_camera(window, app):
    window.arranger.mouse.setChecked(True)
    window.objects = [BOX]
    window.draw()
    az = window.view.az
    click(window, (3, 60), (43, 60))
    assert window.view.az != az and window.objects == [BOX]


def test_objects_dialog(window, app):
    from .scene_ui import Objects

    window.objects = [replace(BOX, y=y) for y in (-100, -60, 60)]
    d = Objects(window)
    d.show()
    with pytest.raises(ValueError):
        d.chosen()
    d.table.selectRow(0)
    d.table.selectionModel().select(
        d.table.model().index(1, 0), d.table.selectionModel().SelectionFlag.Select | d.table.selectionModel().SelectionFlag.Rows
    )
    d.apply(regroup(window.objects, d.chosen()))
    assert [o.group for o in window.objects] == [1, 1, 0] and d.table.item(0, 5).text() == "1"
    d.dx.setValue(20)
    d.shift()
    assert [o.x for o in window.objects] == [320, 320, 300]
    d.remove()
    assert len(window.objects) == 1
    window.history.undo()
    window.history.undo()
    window.history.undo()
    app.processEvents()
    assert [o.group for o in window.objects] == [0, 0, 0] and d.table.rowCount() == 3
    d.close()


def test_station_opens_in_new_tab(window, tmp_path):
    window.confirm = lambda: True  # bez pytania o zapis dwóch zmienionych kart przy zamykaniu
    window.objects = [BOX]
    count = len(window.projects.docs)
    window.commands["station.Mata i pojemniki"].trigger()
    assert len(window.projects.docs) == count + 1 and len(window.objects) == 11
    assert {o.group for o in window.objects} == {0, 1, 2}
    path = tmp_path / "p.robotarm"
    window.write(str(path))
    window.projects.tabs.setCurrentIndex(count - 1)
    assert window.objects == [BOX]
    window.load(str(path))
    assert {o.group for o in window.objects} == {0, 1, 2}


def test_section_window(window):
    window.commands["cad.clip"].trigger()
    d = window.cad.panel
    d.axis.setCurrentIndex(2)
    d.value.setValue(80)
    assert window.cad.section == (0, 0, 1, -80) and d.slider.value() == 80
    d.side.setChecked(True)
    assert window.cad.section == (0, 0, -1, 80)
    window.cad.selected = "ramie"
    d.center()
    parts, _, _ = assembly(window.q, window.cfg)
    assert d.value.value() == pytest.approx(parts.bounds["ramie"][0][2], abs=0.06)
    d.clear()
    assert not any(window.cad.section[:3])

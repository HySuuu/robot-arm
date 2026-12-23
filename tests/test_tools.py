"""Profile narzędzi, TCP, masa, geometria kolizyjna i kreator."""

from dataclasses import replace
from datetime import date
import json

import numpy as np
import pytest

from host.config import load_config
from host.config.fitting import equip, opening, servo
from host.config.tools import (
    ADAPTIVE,
    BUILTIN,
    JENGA,
    TASKS,
    ToolBox,
    ToolMass,
    conflicts,
    document,
    dumps,
    loads,
    matrix,
    parse,
    read,
    require,
)
from host.simulation import tcp
from host.simulation.assembly import assembly, contacts, mesh
from host.simulation.inertia import bodies
from host.simulation.loads import budget
from host.simulation.scene import geometry
from host.simulation.show import jenga
from host.simulation.target import target_plan
from host.simulation.tooling import verify
from host.simulation.tower import Block, pose
from tools import tool_profile

CFG = load_config()
# Obrót osi 5 i pochylenie chwytaka przy dotykaniu punktu.
POSES = [(0, -80), (60, -35), (120, -60), (180, -45), (30, -70), (150, -35), (90, -80), (75, -50)]


def changed(tool=JENGA, **fields):
    return {**document(tool), **fields}


@pytest.mark.parametrize("tool", BUILTIN.values(), ids=BUILTIN)
def test_profile_round_trip(tool, tmp_path):
    path = tmp_path / "profil.json"
    path.write_text(dumps(tool), encoding="utf-8")
    assert read(path) == tool
    verify(tool)


@pytest.mark.parametrize(
    "fields, text",
    [
        (dict(extra=1), "nieznane pole"),
        (dict(revision=0), "poza zakresem"),
        (dict(revision=True), "typ integer"),
        (dict(id="a b"), "niedozwolona"),
        (dict(kind="wkrętak"), "dozwolone"),
        (dict(tcp=[[1, 0, 0, 10], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]), "TCP|tcp"),
        (dict(tcp=[[0, -1, 0, 178], [1, 0, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]), "bez obrotu"),
        (dict(opening_mm=[90, 5]), "minimum"),
        (dict(stl={"adapter_Jenga": "0" * 64}), "wymagane pliki"),
        (dict(max_load_g=-1), "poza zakresem"),
        (dict(capabilities=["klocek", "klocek"]), "powtórzony"),
        (dict(mass=dict(mass_g=100, com_mm=[90, 0, 0], inertia_g_mm2=[1, 1, 5, 0, 0, 0])), "tensor"),
        (dict(boxes=[dict(name="x", center_mm=[0, 0, 0], size_mm=[1, 0, 1])]), "poza zakresem"),
    ],
)
def test_bad_profiles_are_rejected(fields, text):
    with pytest.raises(ValueError, match=text):
        parse(changed(**fields))


def test_non_finite_and_broken_json():
    with pytest.raises(ValueError):
        loads(dumps(JENGA).replace("178.85", "NaN"))
    with pytest.raises(ValueError, match="JSON"):
        loads("{")


def test_changed_mesh_is_detected():
    wrong = replace(JENGA, stl=tuple((n, "0" * 64) for n, _ in JENGA.stl))
    with pytest.raises(ValueError, match="różni się"):
        verify(wrong)


def test_fingerprint_follows_only_motion_data():
    assert replace(JENGA, name="Inna", revision=9).fingerprint == JENGA.fingerprint
    for tool in (
        ADAPTIVE,
        replace(JENGA, tcp=matrix((178.85, 0.1, 0))),
        replace(JENGA, mass=ToolMass(200, (90, 0, 0), (1, 1, 1, 0, 0, 0))),
        replace(JENGA, boxes=(ToolBox("wtyk", (60, 0, 30), (10, 10, 10)),)),
    ):
        assert tool.fingerprint != JENGA.fingerprint


@pytest.mark.parametrize(
    "tool",
    [JENGA, ADAPTIVE, replace(JENGA, tcp=matrix((180, 2, -1.5)))],
    ids=["jenga", "adaptacyjny", "boczny"],
)
def test_tcp_reaches_target(tool):
    cfg = equip(CFG, tool)
    rng = np.random.default_rng(3)
    done = 0
    for _ in range(80):
        xyz = rng.uniform([80, -140, 20], [230, 140, 120])
        start = [90, 90, 90, 90, rng.uniform(0, 180), 90]
        try:
            q = target_plan(cfg, start, list(xyz), float(rng.choice([-90, -60])))[-1][1:]
        except ValueError:
            continue
        done += 1
        assert geometry(q, cfg)[0][-1] == pytest.approx(xyz, abs=1e-6)
        assert assembly(q, cfg)[1] == pytest.approx(xyz, abs=1e-6)
    assert done > 20


def test_side_offset_keeps_block_orientation():
    cfg = equip(CFG, replace(JENGA, tcp=matrix((178.85, 3, 2))))
    block = Block(140, 40, 25)
    q = pose(cfg, block, 30, 75, 1)[1:]
    side = assembly(q, cfg)[0].frames[2][:, 1]
    parts = assembly(pose(CFG, block, 30, 75, 1)[1:], CFG)[0]
    assert abs(side @ parts.frames[2][:, 1]) == pytest.approx(1, abs=1e-6)
    assert geometry(q, cfg)[0][-1] == pytest.approx([140, 40, 30], abs=1e-6)


@pytest.mark.parametrize("tool, width", [(JENGA, 25), (ADAPTIVE, 8), (ADAPTIVE, 30), (ADAPTIVE, 43)])
def test_opening_is_inverse_of_servo(tool, width):
    cfg = equip(CFG, tool)
    assert opening(cfg, servo(cfg, width)) == pytest.approx(width)
    with pytest.raises(ValueError):
        servo(cfg, 95)


def test_active_tool_changes_mass_model():
    own = {name for name, _ in ADAPTIVE.stl}
    assert own <= set(budget(tool=ADAPTIVE)[0]) and not own & set(budget()[0]) - {
        "gniazdo_nadgarstka",
        "pokretlo_blokady",
    }
    assert budget(tool=ADAPTIVE)[1][0] < budget()[1][0]
    body = bodies(CFG)[4]
    i = body.inertia * 1e9
    weighed = ToolMass(
        body.mass * 1000, tuple(body.center * 1000), (i[0, 0], i[1, 1], i[2, 2], i[0, 1], i[0, 2], i[1, 2])
    )
    tool = replace(JENGA, mass=weighed)
    again = bodies(equip(CFG, tool))[4]
    assert again.mass == pytest.approx(body.mass)
    assert again.inertia == pytest.approx(body.inertia)
    assert budget(tool=tool)[1][0] == pytest.approx(budget()[1][0], abs=0.02)
    heavy = replace(JENGA, mass=replace(weighed, mass_g=weighed.mass_g + 100))
    # 100 g w środku masy narzędzia, 482 mm od osi barku.
    assert budget(tool=heavy)[1][0] - budget(tool=tool)[1][0] == pytest.approx(4.82, abs=0.05)


def test_tool_boxes_collide():
    q = [90, 90, 90, 90, 90, 90]
    small = replace(JENGA, boxes=(ToolBox("wtyk", (90, 0, 35), (10, 10, 10)),))
    parts = assembly(q, equip(CFG, small))[0]
    assert mesh(parts.poses["narzedzie_wtyk"][0]).shape == (12, 3, 3)
    assert contacts(parts) == contacts(assembly(q, CFG)[0])
    # Pręt wystaje 60 mm pod szczęki, które są 30 mm nad stołem.
    long = replace(JENGA, boxes=(ToolBox("pret", (200, 0, 0), (77.7, 10, 10)),))
    q = pose(CFG, Block(150, 0, 0), 30, 75, 1)[1:]
    assert not contacts(assembly(q, CFG)[0])
    assert ("narzedzie_pret", "stol") in contacts(assembly(q, equip(CFG, long))[0])


def test_adaptive_fingers_follow_axis_six():
    cfg = equip(CFG, ADAPTIVE)
    closed, opened = (assembly([90] * 5 + [v], cfg)[0] for v in (9, 171))
    assert closed.frames.finger == 0 and opened.frames.finger == 22
    assert "stopka_A" in closed and "szczeka_przednia" not in closed
    assert not contacts(closed) and not contacts(opened)


def test_task_compatibility():
    assert all(not conflicts(JENGA, task) for task in TASKS)
    assert not conflicts(ADAPTIVE, "ruch")
    assert all(conflicts(ADAPTIVE, task) for task in TASKS if task != "ruch")
    able = replace(ADAPTIVE, capabilities=("klocek",))
    assert not conflicts(able, "klocek")
    assert "rozwarcie" in conflicts(able, "wieża")[0]
    with pytest.raises(ValueError, match="ładunek 10 g"):
        require(replace(JENGA, max_load_g=10.0), "klocek")
    with pytest.raises(ValueError, match="Adaptacyjny"):
        jenga(equip(CFG, ADAPTIVE))


def touches(tool, poses, noise=0.0, seed=0):
    """Pozy, w których końcówka tool dotyka jednego punktu, z błędem dotknięcia."""
    rng = np.random.default_rng(seed)
    return [
        target_plan(
            equip(CFG, tool), [90, 90, 90, 90, roll, 90], [270, 30, 120] + rng.normal(0, noise, 3), pitch
        )[-1][1:]
        for roll, pitch in poses
    ]


def test_wizard_recovers_known_tcp():
    true = replace(JENGA, tcp=matrix((181.2, 1.4, -2.3)))
    poses = touches(true, POSES)
    assert len(poses) >= tcp.MINIMUM
    fit = tcp.solve(poses, CFG)
    assert fit.offset == pytest.approx(true.offset, abs=1e-4)
    assert fit.point == pytest.approx([270, 30, 120], abs=1e-4)
    noisy = tcp.solve(touches(true, POSES, 0.3), CFG)
    assert 0.1 < noisy.rms < 0.9
    assert np.all(np.abs(np.subtract(noisy.offset, true.offset)) < 4 * np.array(noisy.std))
    tool = tcp.calibrated(JENGA, noisy, date(2026, 12, 23))
    assert tool.revision == 2 and tool.calibration.points == len(poses)
    assert loads(dumps(tool)) == tool


def test_wizard_rejects_poor_poses():
    poses = touches(JENGA, POSES)
    with pytest.raises(ValueError, match="co najmniej"):
        tcp.solve(poses[:5], CFG)
    same = [[90 + i, 80, 100, 60, 90, 90] for i in range(8)]
    with pytest.raises(ValueError, match="podobne"):
        tcp.solve(same, CFG)
    with pytest.raises(ValueError, match="Poza 2"):
        tcp.solve([poses[0], [90, 5, 90, 90, 90, 90], *poses[2:]], CFG)


def test_command_line(tmp_path, capsys):
    tool_profile.main(["lista"])
    assert "Adaptacyjny" in capsys.readouterr().out
    sheet = tmp_path / "punkty.csv"
    poses = touches(replace(JENGA, tcp=matrix((180, 1, 0))), POSES)
    lines = [";".join(f"{v:.6f}".replace(".", ",") for v in q[:5]) for q in poses]
    sheet.write_text("\n".join([";".join(tcp.FIELDS), *lines, ";;;;"]), encoding="utf-8")
    command = ["kalibruj", str(sheet), "--folder", str(tmp_path / "wyniki")]
    tool_profile.main(command)
    made = read(tmp_path / "wyniki/jenga-v2.json")
    assert made.offset == pytest.approx((180, 1, 0), abs=0.01)
    assert f"błąd pozy {len(poses)};" in (tmp_path / "wyniki/jenga-v2.csv").read_text(encoding="utf-8")
    with pytest.raises(SystemExit):
        tool_profile.main(command)  # nie nadpisuje wyniku
    schema = tmp_path / "schemat.json"
    tool_profile.main(["schemat", str(schema)])
    assert json.loads(schema.read_text(encoding="utf-8"))["title"].startswith("Profil")

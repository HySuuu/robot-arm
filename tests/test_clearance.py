"""Rzeczywiste siatki STL: pozycje ostrzegawcze, wykluczenia, tolerancje i odstępy."""

import json

import numpy as np
import pytest

pytest.importorskip("fcl")

from host.config import load_config
from host.simulation.assembly import assembly, contacts, mesh
from host.simulation.clearance import Gap, Scene, inside
from host.simulation.pairs import DESIGNED, GROUPS, checked, excluded
from host.simulation.tolerances import Tolerances, read_measurements
from tools import check_clearance
from tools.check_clearance import CASES

CFG = load_config()
SAVED = json.loads(CASES.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", SAVED, ids=lambda c: f"R{c['r']}-Z{c['z']}")
def test_warning_position(case):
    parts, tip, _ = assembly(case["angles"], CFG)
    assert np.allclose(tip, [case["r"], 0, case["z"]], atol=0.01)
    assert [list(p) for p in contacts(parts, plate=False)] == case["bryly"]
    scene = Scene(parts)
    for row in case["siatki"]:
        gap = scene.gap(*row["para"])
        assert gap.mm == pytest.approx(row["mm"], abs=0.002)
        assert scene.touching(*row["para"]) == (row["mm"] == 0)


def test_warning_list_is_complete():
    assert len(SAVED) == 9
    assert check_clearance.warnings(CFG) == SAVED


def test_only_three_positions_really_touch():
    touching = {(c["r"], c["z"]) for c in SAVED if any(row["mm"] == 0 for row in c["siatki"])}
    assert touching == {(40, 80), (50, 80), (60, 80)}


def sweep():
    """Każdy przegub w pełnym zakresie oraz obrót nadgarstka z rozwarciem obu chwytaków."""
    for axis, (low, high) in enumerate(CFG.joint_limits[:4]):
        for value in np.arange(low, high + 1, 5):
            q = [90.0] * 6
            q[axis] = min(value, high)
            yield q, None
    for roll in range(0, 181, 30):
        for grip in np.linspace(*CFG.joint_limits[5], 7):
            yield [90, 90, 90, 90, roll, grip], None
        for finger in np.linspace(0, 22, 5):
            yield [90, 90, 90, 90, roll, 90], finger


def test_exclusions_are_justified():
    touched = set()
    for q, finger in sweep():
        scene = Scene(assembly(q, CFG, finger)[0])
        for i, a in enumerate(scene.parts):
            for b in scene.parts[i + 1 :]:
                if not excluded(a, b) or scene.bound(a, b) > 0.01:
                    continue
                if scene.gap(a, b).mm < 0.01:
                    touched.add(frozenset((a, b)))
    # Styk poza listą konstrukcyjną byłby ukrytą kolizją, a zbędny wpis ukrywałby przyszłą.
    assert touched == set(DESIGNED)


def test_unknown_part_is_not_skipped():
    with pytest.raises(KeyError):
        excluded("nowa_czesc", "ramie")


def test_groups_cover_assembly():
    names = {n for f in (None, 0) for n in assembly([90] * 6, CFG, f)[0]}
    assert names == set(GROUPS)
    assert ("ramie", "obrotnica") not in checked(names) and ("obrotnica", "ramie") not in checked(names)


def test_nearest_points_match_brute_force():
    parts = assembly(SAVED[5]["angles"], CFG)[0]
    scene = Scene(parts)
    best = scene.nearest()
    assert best.mm == min(scene.gap(*p).mm for p in scene.pairs())
    a, b = best.points
    assert np.linalg.norm(a - b) == pytest.approx(best.mm, abs=1e-4)
    # Punkty leżą na siatkach wskazanych części: najbliższy wierzchołek nie jest bliżej niż odstęp.
    for name, other in ((best.first, b), (best.second, a)):
        assert np.linalg.norm(parts[name].reshape(-1, 3) - other, axis=1).min() >= best.mm - 1e-3


def test_table_and_obstacle():
    parts = assembly(CFG.rest_angles, CFG)[0]
    lowest = min(parts[n].reshape(-1, 3)[:, 2].min() for n in parts if GROUPS[n] > 0)
    assert Scene(parts).table().mm == pytest.approx(float(lowest))
    points = parts["szczeka_tylna"].reshape(-1, 3)
    corner = points[points[:, 0].argmax()].astype(float)
    # Ściana boczna przeszkody stoi 1,5 mm przed najdalej wysuniętym punktem szczęki.
    box = corner + [6.5, 0, 0], np.eye(3), np.full(3, 5.0)
    gap = Scene(parts, [box]).gap("szczeka_tylna", "Obiekt 1")
    assert gap.mm == pytest.approx(1.5, abs=0.001)
    assert Scene(parts, [box]).nearest().mm <= gap.mm
    inner = parts.bounds["ramie"][0], np.eye(3), np.full(3, 80.0)
    assert Scene(parts, [inner]).touching("ramie", "Obiekt 1")


def test_part_enclosed_by_another():
    cube = mesh("podstawa_dol")
    low, high = cube.reshape(-1, 3).min(0), cube.reshape(-1, 3).max(0)
    assert not inside(high.astype(float) + 1, cube.astype(float))
    # Punkt w materiale dna, między śrubami.
    assert inside(np.array([1.3, 2.1, low[2] + 1.5]), cube.astype(float))


def test_tolerance_changes_state():
    parts = assembly(SAVED[0]["angles"], CFG)[0]
    gap = Scene(parts).gap("szczeka_przednia", "obrotnica")
    assert Tolerances(0.3, 0).state(parts, gap) == "wolne"
    assert Tolerances(0.3, 1).state(parts, gap) == "w tolerancji"
    assert Tolerances(1.6, 0).state(parts, gap) == "w tolerancji"
    assert Tolerances(0, 0).state(parts, Gap("ramie", "obrotnica", 0)) == "kontakt"
    for bad in (dict(print_mm=-1), dict(joint_deg=float("nan")), dict(measured={"nic": 1})):
        with pytest.raises(ValueError):
            Tolerances(**bad)


@pytest.mark.parametrize("axis", range(5))
def test_joint_error_matches_model(axis):
    """Zapas od błędu osi porównany z ponownym złożeniem modelu przy obróconej osi."""
    q = [90, 100, 100, 60, 60, 90]
    parts = assembly(q, CFG)[0]
    gap = Scene(parts).gap("szczeka_tylna", "podstawa_pokrywa")
    changes = []
    for sign in (-1, 1):
        moved = list(q)
        moved[axis] += sign * 0.1
        changes.append(abs(Scene(assembly(moved, CFG)[0]).gap(*gap.pair).mm - gap.mm))
    # Suma po wszystkich osiach nie może być mniejsza niż wpływ pojedynczej osi.
    assert Tolerances(0, 0.1).motion(parts, gap) >= max(changes) - 0.01


def test_measurements(tmp_path):
    path = tmp_path / "pomiary.csv"
    head = "czesc;nominalnie_mm;zmierzono_mm\n"
    path.write_text(head + "ramie;34;34,4\nramie;75,8;75.7\nobrotnica;110;110\n", encoding="utf-8")
    found = read_measurements(path)
    assert found == pytest.approx({"ramie": 0.25, "obrotnica": 0.05})
    tol = Tolerances(measured=found)
    assert tol.surface("obrotnica") == 0.05 and tol.surface("czop1") == 0.3
    assert tol.surface("Obiekt 1") == 0
    for bad in ("nic;1;1\n", "ramie;34;\n", "ramie;34;43\n", "ramie;-1;-1\n"):
        path.write_text(head + bad, encoding="utf-8")
        with pytest.raises(ValueError, match="Wiersz 2"):
            read_measurements(path)
    path.write_text("a;b\n", encoding="utf-8")
    with pytest.raises(ValueError, match="kolumny"):
        read_measurements(path)


def test_mount_clearance():
    rows = check_clearance.mount(CFG, SAVED[-1:])
    assert {row[2] for row in rows} == {"Jenga", "adaptacyjny"}
    for *_, tool, _roll, gap, _parts in rows:
        assert gap.first in check_clearance.MOUNT and gap.second in check_clearance.TURRET
        # Wynik jest najgorszym z obrotów, więc typowe 90° nie może być bliżej.
        middle = assembly([*SAVED[-1]["angles"][:4], 90, 90], CFG, check_clearance.FINGERS[tool])[0]
        pairs = [(a, b) for a in check_clearance.MOUNT if a in middle for b in check_clearance.TURRET]
        assert gap.mm <= Scene(middle).nearest(pairs).mm


def test_report(tmp_path):
    path = tmp_path / "raport.json"
    report = check_clearance.main(["--json", str(path)])
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert len(saved["pozycje"]) == 9 and len(saved["mocowanie"]) == 18
    assert saved["pozycje"][0]["mm"] == report["pozycje"][0]["mm"]
    assert ["podstawa_pokrywa", "obrotnica"] in [row["para"] for row in saved["luzy"]]


def test_box_test_never_misses_contact():
    pytest.importorskip("scipy")
    pytest.importorskip("trimesh")
    from tools.compare_collisions import compare

    rows = compare(CFG, 20)["metody"]
    assert all(row["pominiete"] == 0 for row in rows.values())
    assert rows["trimesh"]["pozycje_z_kontaktem"] == rows["FCL"]["pozycje_z_kontaktem"] > 0
    assert rows["AABB"]["falszywe_alarmy"] >= rows["OBB"]["falszywe_alarmy"]

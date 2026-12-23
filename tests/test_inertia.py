from dataclasses import replace

import numpy as np
import pytest

from host.config import load_config
from host.simulation.assembly import mesh
from host.simulation.inertia import BODIES, bodies, combine, components, cuboid, tensor
from host.simulation.loads import SHARE, budget
from tools import mass_model

CFG = load_config()
PARTS = ("ramie", "przedramie", "chwytak_baza", "obrotnica", "szczeka_tylna")


@pytest.mark.parametrize("name", PARTS)
def test_tensor_matches_trimesh(name):
    trimesh = pytest.importorskip("trimesh")
    points = mesh(name).reshape(-1, 3).astype(float)
    surface = trimesh.Trimesh(points, np.arange(len(points)).reshape(-1, 3))
    volume, center, inertia = tensor(mesh(name))
    sign = np.sign(surface.volume)
    assert volume == pytest.approx(abs(surface.volume), rel=1e-6)
    assert center == pytest.approx(surface.center_mass, abs=1e-3)
    assert inertia == pytest.approx(sign * surface.moment_inertia, rel=1e-4, abs=inertia.max() * 1e-4)


def test_combined_halves_equal_whole():
    whole = cuboid(2.0, (4, 2, 1))
    half = cuboid(1.0, (2, 2, 1))
    result = combine([(1.0, np.array([x, 0.0, 0.0]), half) for x in (-1.0, 1.0)])
    assert (
        result.mass == 2
        and result.center == pytest.approx(np.zeros(3))
        and result.inertia == pytest.approx(whole)
    )


def test_every_moving_part_belongs_to_a_body():
    rows = budget()[0]
    found = components(CFG)
    assert set(rows) - {"klocek"} <= set(found)
    assert {"obrotnica", "wspornik_A", "wspornik_B", "servo1"} <= set(found)
    moving = sum(m for body, m, _, _ in found.values() if body)
    assert moving == pytest.approx(sum(r[0] for r in rows.values()) - rows["klocek"][0])
    for part in bodies(CFG):
        values = np.linalg.eigvalsh(part.inertia)
        assert values[0] > 0 and values[0] + values[1] >= values[2]
    assert len(bodies(CFG)) == len(BODIES)


def test_weighed_mass_changes_arm_and_turret():
    heavy = replace(CFG, masses={"obrotnica": 200.0})
    assert bodies(heavy)[0].mass - bodies(CFG)[0].mass == pytest.approx(
        0.2 - components(CFG)["obrotnica"][1] / 1000
    )
    assert budget(masses={"obrotnica": 200})[1] == budget()[1]


@pytest.mark.parametrize(
    "text",
    [
        "masses: 3",
        "masses: {ramie: 0}",
        "masses: {ramie: [1]}",
        "drives: {coulomb_nm: [1, 2]}",
        "drives: {x: 1}",
        "drives: {coulomb_nm: 3}",
        "drives: {backlash_deg: [1, 1, 1, 1, -1]}",
        "drives: {measured: 1}",
    ],
)
def test_bad_configuration(tmp_path, text):
    path = tmp_path / "config.yaml"
    path.write_text(text + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(path)


def test_sheet(tmp_path):
    path = tmp_path / "masy.csv"
    path.write_text(
        "element;sztuk;masa_g;uwagi\nramie;1;101,5;\nklocek;10;180;\nczop1;1;;\n", encoding="utf-8"
    )
    masses = mass_model.read(path)
    assert masses == {"ramie": 101.5, "klocek": 18.0}
    config = tmp_path / "config.yaml"
    config.write_text(mass_model.section(masses), encoding="utf-8")
    assert load_config(config).masses == masses
    for text in ("ramie;1;-3;", "ramie;0;3;", "nic;1;3;", "ramie;1;x;"):
        path.write_text(f"element;sztuk;masa_g;uwagi\n{text}\n", encoding="utf-8")
        with pytest.raises(ValueError):
            mass_model.read(path)


def test_blank_sheet_lists_every_element():
    path = mass_model.Path(__file__).parents[1] / "docs/masy_wydrukow.csv"
    names = [row.split(";")[0] for row in path.read_text(encoding="utf-8-sig").splitlines()[1:]]
    assert names == [*mass_model.PRINTS, *mass_model.OTHER]
    with pytest.raises(ValueError, match="żadnej masy"):
        mass_model.read(path)


def test_voxels_and_print_share():
    pytest.importorskip("scipy")
    solid, _ = mass_model.voxels(mesh("ramie"), 0.8)
    assert solid.sum() * 0.8**3 == pytest.approx(tensor(mesh("ramie"))[0], rel=0.03)
    share, shift = mass_model.printed("nadgarstek", 0.8)
    assert mass_model.INFILL < share < 1 and np.abs(shift).max() < 3


def test_default_share_follows_print_settings():
    pytest.importorskip("scipy")
    for name in ("ramie", "chwytak_baza", "szczeka_tylna"):
        assert SHARE[name] == pytest.approx(mass_model.printed(name)[0], abs=0.006)
    assert set(SHARE) == set(mass_model.PRINTS)

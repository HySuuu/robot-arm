"""Wymiary klocka z konfiguracji i liczba warstw z modelu ramienia."""

from dataclasses import replace

import pytest

from host.config import BLOCK, BlockConfig, load_config
from host.simulation.stability import footprint, margin
from host.simulation.tower import Block, Lift, feeder, layer_limit, route, slot, travel
from host.simulation.workbench import Obstacle

CFG = load_config()
SMALL = BlockConfig(60, 20, 12, 9)


def read(tmp_path, text):
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    return load_config(path)


def test_dimensions_come_from_yaml(tmp_path):
    assert CFG.block == BLOCK == BlockConfig(75, 25, 15, 18)
    assert read(tmp_path, "block: {length_mm: 60, width_mm: 20, height_mm: 12, mass_g: 9}").block == SMALL
    assert read(tmp_path, "").block == BLOCK


@pytest.mark.parametrize(
    "text",
    [
        "block: {height_mm: 0}",
        "block: {height_mm: .nan}",
        "block: {width_mm: 20}",  # trzy klocki nie dają długości czwartego
        "block: {height_mm: 30}",
        "block: {mass_g: -1}",
        "block: {depth_mm: 15}",
        "block: {length_mm: długi}",
        "block: 75",
    ],
)
def test_bad_dimensions(tmp_path, text):
    with pytest.raises(ValueError, match="block"):
        read(tmp_path, text)


@pytest.mark.parametrize("size", [BLOCK, SMALL])
def test_slots_follow_dimensions(size):
    for i in range(30):
        b = slot(i, size)
        assert b.z == size.height_mm * (i // 3)
        assert b.yaw == (0 if i // 3 % 2 else 90)
    a, b = slot(0, size), slot(2, size)
    assert b.x - a.x == 2 * size.width_mm
    side = footprint(a).max(axis=0) - footprint(a).min(axis=0)
    assert side == pytest.approx([size.width_mm, size.length_mm])
    # Pełna wieża ma zapas połowy szerokości, tak samo na każdej wysokości.
    assert margin([slot(i, size) for i in range(27)]) == pytest.approx(size.width_mm / 2, abs=1e-3)


def test_layer_limit_is_the_last_reachable_one():
    most = layer_limit(CFG)
    assert most > 3
    for column in range(3):
        route(CFG, feeder(), slot(3 * (most - 1) + column))
    with pytest.raises(ValueError, match="Poza zasięgiem"):
        for column in range(3):
            route(CFG, feeder(), slot(3 * most + column))
    assert layer_limit(replace(CFG, block=SMALL)) > most  # niższy klocek
    short = replace(CFG, kinematics=replace(CFG.kinematics, l1_mm=170))
    assert layer_limit(short) < most


def test_wide_block_exceeds_gripper():
    with pytest.raises(ValueError, match="wymaga rozwarcia"):
        route(CFG, feeder(BlockConfig(84, 28, 15)), slot(0, BlockConfig(84, 28, 15)))


def test_travel_clears_the_tower():
    assert [travel(slot(3 * layer)) for layer in range(3)] == [60, 60, 60]
    for layer in range(20):
        b = slot(3 * layer)
        assert travel(b) - 3 - (b.z + b.height) >= 12  # dno niesionego klocka nad układaną warstwą


@pytest.mark.parametrize("size,index", [(BLOCK, 16), (SMALL, 4), (SMALL, 22)])
def test_lift_to_layer(size, index):
    cfg = replace(CFG, block=size)
    placed = [slot(i, size).obstacle() for i in range(index // 3 * 3)]
    lift = Lift(cfg, feeder(size), slot(index, size), None, placed)
    _, brick = lift.frame(lift.duration)
    assert lift.success()
    assert brick.center[2] == pytest.approx(size.height_mm * (index // 3 + 0.5))
    assert lift.stability(placed) == pytest.approx(size.width_mm / 2, abs=0.01)


def test_obstacle_dimensions():
    assert Block(300, 0, 0, size=SMALL).obstacle().box[2].tolist() == [30, 10, 6]
    with pytest.raises(ValueError, match="Klocek"):
        Obstacle("Klocek Jenga", 0, 0, 0, 25, 75, 15, 0)

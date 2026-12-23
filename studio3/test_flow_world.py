"""Program podnosi klocek w PyBullet, a debugger wraca do stanu razem z fizyką."""

from dataclasses import replace

import pytest

pytest.importorskip("pybullet")

from host.config import load_config
from host.simulation.tower import Block, pose
from host.simulation.workbench import Obstacle, record
from host.stand import PICK_R

from .debugger import END, Debugger, compare, prepare, read_jsonl, replay, write_jsonl
from .flow import MAIN, Program, Sensors
from .flow_world import Blocks
from .test_flow import chain

CFG = load_config()
BLOCK = Block(PICK_R, 0, 0)
STEPS = [(80, 87), (3, 87), (3, 60), (80, 60)]  # wysokość końcówki i rozwarcie


def move(height, gap):
    q = pose(CFG, BLOCK, height, gap, 1)[1:]
    return "Pozycja", {f"q{i}": f"{v!r}°" for i, v in enumerate(map(float, q), 1)}


def program():
    f = chain(*(move(*s) for s in STEPS), ("Warunek", dict(left="@klocek", rel="≥", right="1")), ("Oś", dict(axis="1", angle="110°")))
    f.add("Startowa")
    f.blocks[6].other = 8
    return Program({MAIN: f})


def setup(objects=None):
    objects = objects or [BLOCK.obstacle()]
    start = pose(CFG, BLOCK, *STEPS[0], 1)[1:]
    return prepare(program(), start, CFG, {}, Sensors(), objects=[record(o) for o in objects])


def test_lift_selects_branch():
    trace, reason = replay(setup(), CFG)
    assert reason == END and trace[-1].step.op == "Oś"
    x, y, z = trace[-1].bodies[0][:3]
    assert z == pytest.approx(84.5, abs=1) and y > 80  # klocek pojechał z ramieniem
    away = replace(BLOCK, x=BLOCK.x - 60, y=90).obstacle()
    trace, _ = replay(setup([away]), CFG)
    assert trace[-1].step.op == "Startowa"
    assert trace[-1].bodies[0][:3] == pytest.approx((away.x, away.y, 7.5), abs=0.5)


def test_restore_in_every_place():
    """Stan zapisany w trakcie chwytu i przenoszenia daje ten sam dalszy ciąg."""
    d = Debugger(setup(), CFG)
    for i in range(7):
        d.save(str(i))
        d.go("step")
    whole = list(d.trace)
    for i in (5, 0, 3, 6, 1, 4, 2):
        d.restore(str(i))
        assert len(d.trace) == i
        assert compare(d.finish(), whole) is None
    d.drop("3")
    d.close()


def test_replay_from_file_is_exact():
    s = setup()
    trace, reason = replay(s, CFG)
    again, rows, _ = read_jsonl(write_jsonl(s, trace, reason))
    assert replay(again, CFG)[0] == trace and rows == trace


def test_only_blocks_move():
    box = Obstacle("Prostopadłościan", 0, 300, 0, 40, 40, 40, 0)
    d = Debugger(setup([BLOCK.obstacle(), box]), CFG)
    assert len(d.places()) == 1
    d.close()


def test_other_tool_is_rejected():
    with pytest.raises(ValueError, match="Jenga"):
        Blocks(replace(CFG, tool=replace(CFG.tool, id="inne", kind="adaptacyjny")), CFG.rest_angles, [])

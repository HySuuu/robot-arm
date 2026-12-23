"""Reguły samodzielnej pracy na danych z PyBullet, a nie z uproszczonego stołu."""

from dataclasses import replace

import pytest

pytest.importorskip("pybullet")

from host.config import load_config
from host.simulation.tower import slot

from .autonomy import Failure, Force, Grip, Rules, Stopped, verify
from .grasp import Trial, grasp
from .placing import Release, place

CFG = load_config()
RULES = Rules.of(CFG)
ADC_PER_N = 1000.0  # założenie: 0,6 N daje 600 jednostek. Prawdziwy FSR wymaga kalibracji.


def replay(trial):
    """Podaje regułom nacisk z symulacji chwytu próbkowany co 50 ms."""
    rows = []
    result = grasp(CFG, trial, sink=rows)
    step = rows[1][0] - rows[0][0]
    every = max(1, round(0.05 / step))
    grip = Grip(RULES)
    grip.before([Force(-i, 0.0) for i in range(3)])
    closing = rows[0][1]
    held = [Force(t, min(1023.0, n * ADC_PER_N)) for t, phase, n, *_ in rows[::every] if phase != closing]
    grip.after(held[:3])
    for f in held:
        grip.keep(f)
    return result


def test_firm_grasp_is_confirmed():
    assert replay(Trial())["utrzymany"]


def test_slipping_block_stops_transport():
    with pytest.raises(Stopped) as error:
        replay(Trial(mass_g=400, torque_ncm=1.8, acceleration=20))
    assert error.value.failure in (Failure.LOST, Failure.EMPTY)


@pytest.mark.parametrize("dy,good", [(0, True), (1, False)])
def test_simulated_release_is_judged_from_position(dy, good):
    """Klocek oparty na sąsiedzie jest za wysoko i przechylony, choć w planie może wyglądać na dobry."""
    r = place(Release(layers=2, dy_mm=dy))
    assert r["dobrze"] is good
    goal = slot(5)
    seen = replace(goal, x=goal.x, y=goal.y + r["blad_mm"], z=0).obstacle()
    camera = (goal.x, goal.y, 900)
    result = verify([(1, seen)], goal, camera, height=goal.z + 15 + r["nad_miejscem_mm"])
    assert result.fits(RULES) is good
    without_height = verify([(1, seen)], goal, camera)
    assert without_height.fits(RULES)  # sama kamera tego nie wykrywa, dlatego trzeba to opisać

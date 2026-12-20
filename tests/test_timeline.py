from itertools import permutations
from unittest.mock import Mock

import pytest

from host.config import load_config
from host.simulation.show import sample
from host.ui.festival import available
from host.ui.timeline import edit, key_times, teach

CFG = load_config()
HOME = [1.0, *CFG.rest_angles]


def test_insert_and_replace():
    rows = [HOME]
    target = HOME.copy()
    target[1] = 15
    updated = edit(rows, 1, target, True, CFG)
    assert rows == [HOME]
    target[1] = 45
    assert updated[1][1] == 15
    assert edit(updated, 1, HOME, False, CFG) == [HOME, HOME]


@pytest.mark.parametrize("value", [-1, 200, float("nan")])
def test_bad_angle(value):
    with pytest.raises(ValueError):
        edit([], 0, [1, value, *HOME[2:]], True, CFG)


def test_capacity():
    with pytest.raises(ValueError):
        edit([HOME] * 200, 200, HOME, True, CFG)


def test_time_after_speed_limits():
    assert key_times([], CFG) == ([], [])
    assert key_times([HOME], CFG)[1] == [0]
    target = [0.1, 0, *HOME[2:]]
    moves, times = key_times([HOME, target], CFG)
    assert times[-1] > 0.1
    assert sample(moves, times[-1] / 2)[1][0] == pytest.approx(45)


def test_teach_only_offline():
    app = Mock()
    app.cfg = CFG
    app.program.rows = []
    app.tabs.index.return_value = 0
    app.program.seconds.get.return_value = "1,5"
    app.values = [Mock() for _ in CFG.joints]
    for v, a in zip(app.values, CFG.rest_angles):
        v.get.return_value = a
    teach(app)
    assert not app.program.rows
    app.live.session = None
    teach(app)
    assert app.program.rows == [[1.5, *CFG.rest_angles]]


def test_all_column_orders():
    for order in permutations(range(3)):
        for layer in range(3):
            used = list(range(3 * layer))
            for choice in order:
                assert choice in available(used)
                used.append(3 * layer + choice)
            assert available(used) == ([0, 1, 2] if layer < 2 else [])

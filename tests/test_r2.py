from dataclasses import replace
import math

import pytest

from host.config import load_config
from host.simulation.assembly import assembly
from tools.load_budget import budget, shoulder_load, springs


def test_spring_direction_and_minimum():
    aligned = math.degrees(math.atan2(34, -15))
    length, torque = springs(aligned)
    assert length == pytest.approx(125 - math.hypot(15, 34))
    assert torque == pytest.approx(0)
    assert springs(15)[1] > 0 > springs(150)[1]


def test_horizontal_and_vertical_gravity():
    moments = budget()[1]
    assert shoulder_load(moments, (0, 0, 0))[0] == pytest.approx(moments[0])
    assert shoulder_load(moments, (90, 90, 90))[0] == pytest.approx(0)


def test_old_link_rejected():
    cfg = load_config()
    with pytest.raises(ValueError, match="200"):
        assembly(cfg.rest_angles, replace(cfg, kinematics=replace(cfg.kinematics, l1_mm=140)))

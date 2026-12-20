from types import SimpleNamespace

import numpy as np
import pytest

from host.config import load_config
from host.simulation.assembly import assembly, contacts, draw_model, spring_meshes
from host.ui.r2 import load_text, telemetry
from tools.load_budget import budget

CFG = load_config()


@pytest.mark.parametrize("deg", [0, 11, 22])
def test_adaptive_geometry(deg):
    parts, tip, gap = assembly(CFG.rest_angles, CFG, deg)
    assert "adapter_Jenga" not in parts and "korpus_adaptacyjny" in parts
    assert "gniazdo_nadgarstka" in parts and not contacts(parts)
    assert gap == pytest.approx(8 + 94 * np.sin(np.radians(deg)))
    axis = parts.frames[2][:, 1]
    for name, sign in (("stopka_A", -1), ("stopka_B", 1)):
        assert np.min(sign * ((parts[name] - tip) @ axis)) == pytest.approx(gap / 2, abs=0.01)
    assert all(np.isfinite(t).all() for t, _ in spring_meshes(parts.frames).values())


def test_independent_profiles():
    fixed, _ = draw_model(CFG.rest_angles, CFG)
    adaptive, _ = draw_model(CFG.rest_angles, CFG, finger_deg=0)
    assert np.count_nonzero(fixed != adaptive) > 500
    with pytest.raises(ValueError):
        assembly(CFG.rest_angles, CFG, 23)


@pytest.mark.parametrize("state,age,valid", [("USB", 0.4, True), ("USB", 1, False), ("DEMO", 0, False)])
def test_pos(state, age, valid):
    pos = SimpleNamespace(timestamp=10, fsr=0, angles=CFG.rest_angles)
    sample = (None, CFG.rest_angles, pos, state, True, None, 25)
    mode, angles, status = telemetry(sample, [], 10 + age)
    assert "STOP" in mode
    assert (status is pos) == valid
    assert "kgf" in load_text(angles, CFG, budget()[1])


def test_offline():
    assert telemetry(None, CFG.rest_angles, 0)[2] is None

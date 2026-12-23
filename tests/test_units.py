import math
import subprocess
import sys

import pytest

from host.config import KinematicsConfig
from host.ik import geom_to_servo, servo_to_geom
from host.units import Deg, Rad, ServoDeg, to_deg, to_rad


def test_conversion():
    assert to_rad(Deg(180)) == pytest.approx(math.pi)
    assert to_deg(to_rad(Deg(-37.5))) == pytest.approx(-37.5)
    assert to_deg(Rad(math.pi / 2)) == pytest.approx(90)


def test_servo_and_geometry_round_trip():
    kin = KinematicsConfig()
    servos = (ServoDeg(70), ServoDeg(110), ServoDeg(95))
    assert geom_to_servo(*servo_to_geom(*servos, kin), kin) == pytest.approx(servos)


@pytest.mark.parametrize(
    "line, ok",
    [
        ("forward_kinematics_2d(Deg(10), Deg(20))", True),
        ("forward_kinematics_2d(Rad(0.1), Deg(20))", False),
        ("forward_kinematics_2d(ServoDeg(90), Deg(20))", False),
        ("to_rad(Mm(5))", False),
        ("servo_to_geom(Deg(1), Deg(2), Deg(3), KinematicsConfig())", False),
    ],
)
def test_mypy_rejects_mixed_units(tmp_path, line, ok):
    pytest.importorskip("mypy")
    path = tmp_path / "probka.py"
    path.write_text(
        "from host.config import KinematicsConfig\n"
        "from host.ik import forward_kinematics_2d, servo_to_geom\n"
        "from host.units import Deg, Mm, Rad, ServoDeg, to_rad\n" + line + "\n",
        encoding="utf-8",
    )
    run = subprocess.run(
        [sys.executable, "-m", "mypy", "--follow-imports=silent", "--ignore-missing-imports", str(path)],
        capture_output=True,
        text=True,
    )
    assert (run.returncode == 0) == ok, run.stdout + run.stderr
    assert ok or "arg-type" in run.stdout

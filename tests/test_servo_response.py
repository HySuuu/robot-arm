import json
import math

import numpy as np
import pytest

from host.simulation.actuator import Response, Servo, fit, respond
from tools import servo_response


def test_first_order_curve():
    t = np.linspace(0, 0.6, 121)
    angle = respond(Response(delay_s=0.1, lag_s=0.1), t, np.full(121, 10.0) * (t > 0))
    # Polecenie z t = 0 obowiązuje od pierwszej próbki po starcie, czyli od 5 ms.
    expected = 10 * (1 - np.exp(-np.maximum(0, t - 0.105) / 0.1))
    assert angle == pytest.approx(expected, abs=0.3)


def test_deadband_ignores_small_commands():
    servo = Servo(Response(deadband_deg=2), [50.0, 50.0])
    assert servo.step([50.9, 49.1], 0.01).tolist() == [50, 50]
    assert servo.step([53, 40], 0.01).tolist() == pytest.approx([52, 41])
    # Bez strefy każde polecenie działa, a idealne serwo osiąga cel w jednym kroku.
    assert Servo(Response(), 50.0).step(50.1, 0.01) == pytest.approx(50.1)


def test_speed_limit():
    t = np.linspace(0, 1, 101)
    angle = respond(Response(speed_deg_s=60), t, np.where(t > 0, 30.0, 0.0))
    assert np.diff(angle).max() == pytest.approx(0.6) and angle[-1] == pytest.approx(30)


@pytest.mark.parametrize(
    "truth", [Response(0.06, 0.08, 1.5), Response(0.015, 0.03, 0.0), Response(0.12, 0.2, 2.5)]
)
def test_fit_recovers_parameters(truth):
    t = np.arange(0, 4, 0.02)
    command = 90 + 20 * (t > 0.5) - 35 * (t > 2) + 1.0 * (t > 3.2)
    noise = np.random.default_rng(1).normal(0, 0.1, len(t))
    found, error = fit(t, command, respond(truth, t, command) + noise)
    assert found.delay_s == pytest.approx(truth.delay_s, abs=0.012)
    assert found.lag_s == pytest.approx(truth.lag_s, abs=0.012)
    assert found.deadband_deg == pytest.approx(truth.deadband_deg, abs=0.3) and error < 0.2


def test_wrong_data():
    for wrong in (dict(delay_s=-1), dict(lag_s=math.nan), dict(deadband_deg=90), dict(speed_deg_s=0)):
        with pytest.raises(ValueError):
            Response(**wrong)
    with pytest.raises(ValueError):
        respond(Response(), [0, 0], [1, 2])
    with pytest.raises(ValueError, match="1°"):
        fit([0, 1], [5, 5], [5, 5])


def test_tool(tmp_path, capsys):
    t = np.arange(0, 2, 0.02)
    command = 90 + 20.0 * (t > 0.5)
    angle = respond(Response(0.05, 0.1, 1), t, command)
    rows = [";".join(f"{v:.4f}".replace(".", ",") for v in r) for r in zip(t, command, angle)]
    path = tmp_path / "proba.csv"
    path.write_text("\n".join(["t_s;zadane_deg;zmierzone_deg", *rows]), encoding="utf-8")
    servo_response.main([str(path), "--json", str(tmp_path / "wynik.json")])
    assert "Stała czasowa" in capsys.readouterr().out
    assert json.loads((tmp_path / "wynik.json").read_text(encoding="utf-8"))["lag_s"] == pytest.approx(
        0.1, abs=0.01
    )
    for text in ("a;b;c\n1;2;3", "t_s;zadane_deg;zmierzone_deg\n1;x;3"):
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError):
            servo_response.read(path)

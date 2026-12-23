"""Raport sprężyn łączy modele host i Studio 3, dlatego test leży tutaj."""

import csv

import numpy as np
import pytest

from host.config import SpringsConfig, load_config
from host.simulation.springs import pair_moment
from tests.test_springs import OTHER, filled
from tools import measure_springs, spring_report


def test_models_agree_on_same_samples():
    pair = SpringsConfig(b=OTHER)
    for item in spring_report.compare(load_config(), {"próba": pair}):
        assert len(item.times) == len(item.q) == len(item.gravity) == len(item.net["próba"])
        assert max(item.difference.values()) < 1e-9
        shoulder = item.q[:, 1]
        assert item.gravity - item.net["próba"] == pytest.approx(pair_moment(shoulder, pair))


def test_uncertainty_is_repeatable_and_covers_model():
    pair = SpringsConfig()
    first, second = (spring_report.uncertainty(pair, count=2000) for _ in range(2))
    assert np.array_equal(first.low, second.low)
    middle = pair_moment(spring_report.ANGLES, pair)
    assert (first.low <= middle).all() and (middle <= first.high).all()
    assert first.turn[0] < 113.8 < first.turn[2]
    with pytest.raises(ValueError):
        spring_report.uncertainty(pair, count=1)


def test_model_report_is_not_a_measurement(tmp_path):
    spring_report.report(tmp_path, count=500, draw_plots=False)
    text = (tmp_path / "raport.md").read_text(encoding="utf-8")
    assert "model, bez pomiaru" in text and "Model a pomiar siły" not in text
    rows = list(csv.DictReader((tmp_path / "katy.csv").open(encoding="utf-8"), delimiter=";"))
    assert len(rows) == 136 and float(rows[0]["moment_pary_kgf_cm"]) == pytest.approx(5.1827)


def test_report_with_sheet(tmp_path):
    pytest.importorskip("matplotlib")
    result = tmp_path / "wynik.json"
    measure_springs.main([str(filled(tmp_path)), "--json", str(result)])
    assert not spring_report.report(tmp_path / "raport", measurement=result, count=500)[2]
    text = (tmp_path / "raport/raport.md").read_text(encoding="utf-8")
    assert "Źródło parametrów: pomiar." in text and "Model a pomiar siły" in text
    assert len(list((tmp_path / "raport").glob("*.png"))) == 4

"""Zmierzony komplet i kolejność odporna w planerze wieży oraz raport stabilności."""

from dataclasses import replace
import json
from pathlib import Path

import pytest

from host.config import BLOCK, load_config
from host.simulation.physics import Material
from host.simulation.stacking import Piece, Spread, read_set
from tools import tower_report

from .jenga import attempt, build, check_pieces

CFG = load_config()


def piece(number, grams=18.0, com=(0.0, 0.0)):
    return Piece(replace(BLOCK, mass_g=grams), com, number)


def test_plan_uses_measured_blocks():
    pieces = [piece(11, 30, (2, 0)), piece(12, 14), piece(13, 20)]
    trials, report = build(CFG, 3, pieces=pieces, spread=Spread())
    assert report["completed"] == 3 and [s["block_id"] for s in report["steps"]] == [11, 12, 13]
    assert [round(t.frames[-1][2].material.mass_kg * 1000) for t in trials] == [30, 14, 20]
    assert report["supports"][0]["mass_g"] == 64
    assert report["tolerance"]["stable"] == 1 and report["tolerance"]["neighbour_hits"] > 0.5
    json.dumps(report, allow_nan=False)


def test_heavy_block_slips():
    trials, report = build(CFG, 1, pieces=[piece(1, 80)])
    assert report["completed"] == 0 and trials[0].reason == "Poślizg"


def test_offset_mass_rejects_accepted_trial():
    trial = attempt(CFG, 1, None, [], Material(), 2.0, lambda: False)
    assert not trial.reason
    check_pieces(trial, [1], [piece(1, 18, (0, 11))], BLOCK, 2.0)
    assert trial.reserve == pytest.approx(1.5) and "margines" in trial.reason


def test_short_set():
    with pytest.raises(ValueError, match="Komplet ma 1"):
        build(CFG, 2, pieces=[piece(1)])


def test_report(tmp_path):
    lines = tower_report.report(tmp_path, layers=2, samples=40)
    text = (tmp_path / "raport.md").read_text(encoding="utf-8")
    assert text.splitlines() == lines
    assert "| 6 | 100%" in text and "beam search" in text
    assert len((tmp_path / "zapasy.csv").read_text(encoding="utf-8").splitlines()) == 41
    with pytest.raises(ValueError, match="Zasięg"):
        tower_report.report(tmp_path, layers=30)


def test_report_of_template(tmp_path, capsys):
    path = Path(tower_report.__file__).parents[1] / "docs" / "komplet_klockow.yaml"
    assert len(read_set(path.read_text(encoding="utf-8"))) == 9
    tower_report.main([str(tmp_path / "r"), "--set", str(path), "--samples", "20", "--xy", "0"])
    assert "9 klocków" in capsys.readouterr().out


def test_dialog_loads_set(window, tmp_path, monkeypatch):
    from .jenga_ui import QFileDialog, QMessageBox, Tower

    good, bad = tmp_path / "a.yaml", tmp_path / "b.yaml"
    good.write_text("blocks: [{mass_g: 17}, {mass_g: 19}]", encoding="utf-8")
    bad.write_text("blocks: 3", encoding="utf-8")
    d = Tower(window)
    seen = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: seen.append(a[2]))
    try:
        for path, count, text in ((good, 2, "Komplet: 2"), (bad, 2, "Komplet: 2"), ("", None, "Komplet klocków…")):
            monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, path=path: (str(path), ""))
            d.load_kit()
            assert (d.pieces and len(d.pieces)) == count and text in d.kit.text()
            assert d.inputs[1].isEnabled() == (not d.pieces)
        assert len(seen) == 1
    finally:
        d.reject()

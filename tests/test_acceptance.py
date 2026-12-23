"""Arkusze odbioru i powtarzalności."""

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from tools.acceptance import CYCLES, SHEET, acceptance, main, repeatability, rows

DOCS = Path(__file__).resolve().parents[1] / "docs"


def save(path, columns, data):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        out = csv.DictWriter(file, columns, delimiter=";")
        out.writeheader()
        out.writerows(data)
    return path


def filled(**change):
    data = rows(DOCS / "odbior_prototypu.csv", SHEET)
    for r in data:
        r.update(wynik=(r["maksimum"] or "tak"), osoba="Test", data="2027-01-31", **change)
    return data


def test_repository_sheets_are_empty(capsys):
    """W repozytorium nie ma wpisanych wyników, więc prototyp nie jest dopuszczony."""
    report = acceptance(DOCS / "odbior_prototypu.csv")
    assert report["tak"] == report["nie"] == 0 and not report["komplet"]
    assert main(["odbior", str(DOCS / "odbior_prototypu.csv")]) == 1
    assert "niedopuszczony" in capsys.readouterr().out
    with pytest.raises(ValueError, match="nie ma jeszcze pomiarów"):
        repeatability(DOCS / "powtarzalnosc.csv")


def test_complete_sheet_is_not_an_approval(tmp_path, capsys):
    path = save(tmp_path / "a.csv", SHEET, filled())
    assert main(["odbior", str(path)]) == 0
    assert "podejmuje osoba" in capsys.readouterr().out


@pytest.mark.parametrize(
    "change, key",
    [
        ({"wynik": "6,5"}, "nie"),
        ({"wynik": "4.7"}, "nie"),
        ({"wynik": ""}, "brak"),
        ({"osoba": ""}, "brak"),
        ({"data": ""}, "brak"),
    ],
)
def test_one_bad_point_blocks(tmp_path, change, key):
    data = filled()
    next(r for r in data if r["punkt"] == "Napięcie najniższe").update(change)
    report = acceptance(save(tmp_path / "a.csv", SHEET, data))
    assert report[key] == 1 and not report["komplet"]


def test_removed_or_wrong_rows(tmp_path):
    with pytest.raises(ValueError, match="Strona 230 V"):
        acceptance(save(tmp_path / "a.csv", SHEET, [r for r in filled() if r["punkt"] != "Strona 230 V"]))
    for change, text in (({"wynik": "chyba"}, "tak albo nie"), ({"data": "31.01.2027"}, "data")):
        data = filled()
        data[0].update(change)
        with pytest.raises(ValueError, match=text):
            acceptance(save(tmp_path / "a.csv", SHEET, data))
    data = filled()
    with pytest.raises(ValueError, match="powtarza"):
        acceptance(save(tmp_path / "a.csv", SHEET, data + data[:1]))


def cycles(points, goal=(200, 0, 100)):
    return [dict(zip(CYCLES, ["P1", i + 1, *goal, *(f"{v:.6f}" for v in p)])) for i, p in enumerate(points)]


def test_known_repeatability(tmp_path):
    # Punkty na przemian 1 mm w obie strony od środka przesuniętego o 3 i 4 mm: AP = 5, RP = 1.
    pts = [(203 + (-1) ** i, 4, 100) for i in range(30)]
    report = repeatability(save(tmp_path / "a.csv", CYCLES, cycles(pts)))
    r = report["punkty"]["P1"]
    assert r["dokladnosc_AP_mm"] == pytest.approx(5) and r["powtarzalnosc_RP_mm"] == pytest.approx(1)
    assert r["dryf_mm"] == pytest.approx(2 / 15) and report["uwagi"] == []


def test_interval_and_json(tmp_path, capsys):
    pts = np.random.default_rng(3).normal((200, 0, 100), 0.5, (12, 3))
    path, out = save(tmp_path / "a.csv", CYCLES, cycles(pts)), tmp_path / "w.json"
    assert main(["powtarzalnosc", str(path), "--json", str(out)]) == 0
    r = json.loads(out.read_text("utf-8"))["punkty"]["P1"]
    low, high = r["RP_95_mm"]
    assert 0 < low < high and low < r["powtarzalnosc_RP_mm"] * 1.2
    assert "orientacyjny" in capsys.readouterr().out


@pytest.mark.parametrize(
    "spoil, text",
    [
        (lambda d: d[:9], "co najmniej 10"),
        (lambda d: d + d[:1], "powtórzony"),
        (lambda d: [d[0] | {"z": ""}, *d[1:]], "brak liczby"),
        (lambda d: [d[0] | {"zadane_x": 1}, *d[1:]], "zadany"),
        (lambda d: [d[0] | {"x": "inf"}, *d[1:]], "brak liczby"),
    ],
)
def test_bad_cycles(tmp_path, spoil, text):
    with pytest.raises(ValueError, match=text):
        repeatability(save(tmp_path / "a.csv", CYCLES, spoil(cycles([(200, 0, 100)] * 12))))


def test_points_are_reachable():
    from host.config import load_config
    from studio3.checker import CollisionChecker
    from studio3.ranking import Ranking, rank

    cfg = load_config()
    goals = {tuple(float(r["zadane_" + k]) for k in "xyz") for r in rows(DOCS / "powtarzalnosc.csv", CYCLES)}
    ranking = Ranking(CollisionChecker(cfg), cfg.rest_angles)
    assert len(goals) == 5 and all(rank(ranking, g, pitch=-60, roll=0, pitch_tolerance=30) for g in goals)

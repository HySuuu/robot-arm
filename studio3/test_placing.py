"""Otwarcie szczęk i wycofanie nad wieżą w PyBullet."""

from dataclasses import replace

import pytest

pytest.importorskip("pybullet")

from host.config import BLOCK
from host.simulation.stacking import Spread

from .placing import Release, place, series


def test_exact_release_lies_flat():
    r = place(Release(layers=2))
    assert r["dobrze"], r
    assert r["blad_mm"] < 0.2 and r["ruch_wiezy_mm"] < 0.3 and abs(r["nad_miejscem_mm"]) < 0.2
    assert not r["kontakt_wycofania"]


def test_block_catches_neighbour_and_gap_helps():
    wedged = place(Release(layers=2, dy_mm=1))
    assert not wedged["dobrze"] and wedged["przechyl_deg"] > 10
    spaced = place(Release(layers=2, dy_mm=1, size=replace(BLOCK, gap_mm=1.5)))
    assert spaced["dobrze"], spaced
    away = place(Release(layers=2, dy_mm=-1))
    assert away["dobrze"] and away["blad_mm"] == pytest.approx(1, abs=0.2)


def test_low_jaw_contact_is_detected():
    """Nisko opuszczone szczęki sięgają sąsiadów, bo są szersze niż klocek. Wystarczy błąd 1 mm wzdłuż klocka."""
    low = place(Release(layers=2, height_mm=2, dx_mm=1))
    assert low["kontakt_otwarcia"] and low["sila_N"] > 0


def test_series_is_repeatable():
    a, b = (list(series(2, Spread(), seed=3)) for _ in range(2))
    assert a == b and a[0]["dx_mm"] != a[1]["dx_mm"]


@pytest.mark.parametrize("bad", [dict(layers=0), dict(neighbours=3), dict(open_s=0), dict(dx_mm=float("nan"))])
def test_bad_release(bad):
    with pytest.raises(ValueError):
        Release(**bad)

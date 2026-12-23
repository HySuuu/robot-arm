"""Ocena długiej sesji z gotowych próbek, bez uruchamiania okna."""

import numpy as np
import pytest

from tools.long_session import evaluate, main, trend


def samples(growth=0.0, handles=0.0, warm=80, n=240):
    t = np.arange(1, n + 1) / 4
    rng = np.random.default_rng(1)
    rss = 300 + warm * (1 - np.exp(-t)) + growth * t / 60 + rng.normal(0, 4, n)
    return np.column_stack(
        [t, t // 2, rss, np.full(n, 20), np.full(n, 16), 7 + handles * t / 60, np.full(n, 40)]
    )


def test_warm_up_and_noise_are_not_a_leak():
    report = evaluate(samples(), [], 30)
    assert report["uwagi"] == [] and abs(report["wzrost_mb_h"]) < 5


@pytest.mark.parametrize(
    "rows, errors, text",
    [(samples(growth=60), [], "pamięć"), (samples(handles=40), [], "uchwyt"), (samples(), ["x"], "błędy")],
)
def test_problems_are_reported(rows, errors, text):
    assert any(text in s for s in evaluate(rows, errors, 30)["uwagi"])


def test_single_spike_does_not_change_trend():
    t, y = np.arange(20.0), np.full(20, 5.0)
    y[7] = 500
    assert trend(t, y) == 0


def test_short_session():
    with pytest.raises(ValueError):
        evaluate(samples(n=5), [], 30)
    with pytest.raises(SystemExit):
        main(["raport", "--minutes", "1"])

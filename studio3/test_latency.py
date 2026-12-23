import pytest

from .latency import LIMIT, Latency, load, main


def sample(n=100):
    lat = Latency()
    for i in range(n):
        ms = 1_000_000
        t = i * 33 * ms
        lat.add(t, t + 5 * ms, t + 15 * ms, t + (16 + i) * ms)
    return lat


def test_percentiles():
    r = sample().report()
    assert r["n"] == 100 and r["razem"]["p50"] == pytest.approx(65.5) and r["razem"]["p95"] == pytest.approx(110.05)
    assert r["oczekiwanie"] == dict(p50=5, p95=5, maks=5) and r["razem"]["maks"] == 115
    assert "n=100" in str(sample())


def test_empty_order_and_limit():
    lat = Latency()
    assert lat.report() == dict(n=0) and "Brak" in str(lat)
    with pytest.raises(ValueError):
        lat.add(10, 5, 20, 30)
    for _ in range(LIMIT + 3):
        lat.add(0, 1, 2, 3)
    assert lat.report()["n"] == LIMIT


def test_csv_round_trip_and_cli(tmp_path, capsys):
    path = tmp_path / "o.csv"
    path.write_text(sample().csv(), encoding="utf-8")
    assert load(path).report()["razem"]["p95"] == pytest.approx(110.05)
    assert main([str(path)]) == 0 and "Próbki: 100" in capsys.readouterr().out
    path.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        main([str(path)])


def test_plot(tmp_path):
    pytest.importorskip("matplotlib")
    path, out = tmp_path / "o.csv", tmp_path / "o.png"
    path.write_text(sample().csv(), encoding="utf-8")
    assert main([str(path), "--plot", str(out)]) == 0 and out.stat().st_size > 5000

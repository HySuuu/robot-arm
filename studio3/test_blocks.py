import pytest

from host.config import load_config

from .blocks import compile_blocks, smooth


def run(rows, track=()):
    cfg = load_config()
    return compile_blocks(cfg, cfg.rest_angles, rows, track)


def test_nested():
    frames = run(
        [
            ("Ustaw", "x 80"),
            ("Powtórz", "3"),
            ("Dodaj", "x 10"),
            ("Jeśli ≥", "x 100"),
            ("Oś", "1 x"),
            ("Koniec", ""),
            ("Koniec", ""),
            ("Czekaj", "80"),
        ]
    )
    assert len(frames) == 32 and frames[-1][0][0] == 110


@pytest.mark.parametrize(
    "row",
    [
        ("Oś", "2 181"),
        ("Oś", "1 nan"),
        ("Czekaj", "999999"),
        ("Dodaj", "unknown 1"),
        ("Powtórz", "3"),
        ("Koniec", ""),
        ("Nagranie", ""),
        ("Pozycja", "90 90"),
    ],
)
def test_bad(row):
    with pytest.raises(ValueError):
        run([row])


def test_record():
    q = load_config().rest_angles
    track = smooth([q, [140, *q[1:]], q])
    assert track[0] == track[-1] == q
    assert 90 < track[1][0] < 140
    assert run([("Nagranie", "")], track)[-1][0] == q

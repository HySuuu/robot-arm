import pytest

from host.config import load_config
from host.motion.filters import AngleFilter, DeadbandFilter, EMAFilter


def test_ema_filter_step_response_and_reset():
    ema = EMAFilter(alpha=0.5)
    assert ema.update([0.0, 100.0]) == pytest.approx([0.0, 100.0])
    assert ema.update([100.0, 100.0]) == pytest.approx([50.0, 100.0])
    assert ema.update([100.0, 100.0]) == pytest.approx([75.0, 100.0])

    ema.reset()
    # Po resecie pierwsza próbka inicjalizuje stan bezpośrednio
    assert ema.update([10.0, 20.0]) == pytest.approx([10.0, 20.0])


def test_ema_filter_validation():
    with pytest.raises(ValueError):
        EMAFilter(alpha=0.0)
    with pytest.raises(ValueError):
        EMAFilter(alpha=1.2)

    ema = EMAFilter(alpha=0.3)
    ema.update([1.0, 2.0])
    with pytest.raises(ValueError):
        ema.update([1.0, 2.0, 3.0])


def test_deadband_suppresses_jitter_and_passes_large_move():
    db = DeadbandFilter(deadband=2.0)
    assert db.update([90.0, 45.0]) == pytest.approx([90.0, 45.0])
    # Drgania poniżej progu 2.0° są tłumione
    assert db.update([91.5, 43.5]) == pytest.approx([90.0, 45.0])
    assert db.update([88.5, 46.9]) == pytest.approx([90.0, 45.0])
    # Zmiana >= 2.0° przechodzi
    assert db.update([92.0, 45.0]) == pytest.approx([92.0, 45.0])

    db.reset()
    assert db.update([50.0, 50.0]) == pytest.approx([50.0, 50.0])


def test_angle_filter_bypasses_gripper_and_clamps():
    cfg = load_config()
    flt = AngleFilter.from_config(cfg)

    out1 = flt.update([90.0, 75.0, 110.0, 90.0, 90.0, 171.0])
    assert out1 == pytest.approx([90.0, 75.0, 110.0, 90.0, 90.0, 171.0])

    # Chwytak (kanał 5) natychmiast przechodzi na 9°, a pozostałe kanały są wygładzane
    out2 = flt.update([180.0, 150.0, 135.0, 180.0, 180.0, 9.0])
    assert out2[5] == pytest.approx(9.0)
    assert 90.0 < out2[0] < 180.0

    # Przycięcie do limitów kanałów nawet przy przekroczeniu na wejściu
    flt_passthrough = AngleFilter(
        alpha=1.0,
        deadband=0.0,
        limits=cfg.joint_limits,
        bypass_channels=(5,),
    )
    clamped = flt_passthrough.update([-10.0, 0.0, 180.0, 200.0, -5.0, 180.0])
    assert clamped == pytest.approx([0.0, 15.0, 135.0, 180.0, 0.0, 171.0])

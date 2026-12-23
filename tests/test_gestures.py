"""Sterowanie dłonią: tożsamość dłoni, profile, filtry, powrót po przerwie i jedyna droga do USB."""

import ast
from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import Mock

import numpy as np
import pytest

from host.config import load_config
from host.main import main
from host.motion.filters import AngleFilter, KalmanFilter, NoiseDeadband, OneEuroFilter, Recovery, smoother
from host.motion.processing import LandmarkProcessor
from host.runtime.control import Channel, Control
from host.vision.hand_latency import Frame, HandLatency
from host.vision.tracking import HandTracker, Operator, load_operator, load_profile, save_profile
from tools import filter_report

CFG = load_config()
SAMPLE = np.load(Path(__file__).parent / "data/przyklad_dlon.npy")


def scene(*items):
    """Dłonie jako (strona, x)."""
    return Obj(
        hand_landmarks=[[Obj(x=x, y=0.5, z=0.0)] * 21 for _, x in items],
        handedness=[[Obj(category_name=side, score=0.95)] for side, _ in items],
    )


def locked(hand="right", x=0.3):
    t = HandTracker(hand, True, 0.5)
    for i in range(4):
        out = t.select(scene(("Right", x), ("Left", 0.8)), i / 30)
    assert out is not None
    return t


# --- 487: dwie dłonie ---


def test_order_of_hands_does_not_matter():
    t = locked()
    for i in range(20):
        items = [("Right", 0.3 + i / 200), ("Left", 0.8)]
        out = t.select(scene(*(items if i % 2 else items[::-1])), 0.2 + i / 30)
        assert out[0, 0] == pytest.approx(0.3 + i / 200, abs=1e-6)


def test_swapped_labels_never_hand_over_control():
    # Model myli strony tak długo, jak chce. Druga dłoń nie przejmuje ramienia, dopóki widać pierwszą.
    t = locked()
    for i in range(60):
        assert t.select(scene(("Left", 0.3), ("Right", 0.8)), 0.2 + i / 30) is None
        assert t.message == "ZAMIANA DLONI"
    results = [t.select(scene(("Right", 0.3), ("Left", 0.8)), 2.2 + i / 30) for i in range(5)]
    assert results[-1][0, 0] == pytest.approx(0.3)


def test_near_swap_without_a_jump_is_refused():
    # Dłonie w odległości 0,1, więc sam limit skoku 0,16 by tego nie zatrzymał.
    t = HandTracker("right", True, 0.5)
    for i in range(4):
        out = t.select(scene(("Right", 0.45), ("Left", 0.55)), i / 30)
    assert out is not None
    assert t.select(scene(("Left", 0.45), ("Right", 0.55)), 0.2) is None and t.message == "ZAMIANA DLONI"


def test_crossing_hands_keep_the_operator():
    t = locked(x=0.2)
    for i in range(121):
        a, b = 0.2 + 0.6 * i / 120, 0.8 - 0.6 * i / 120
        out = t.select(scene(("Right", a), ("Left", b)), 0.2 + i / 30)
        assert out is None or out[0, 0] == pytest.approx(a, abs=1e-6)
    assert out is not None


def test_new_hand_needs_the_first_to_leave():
    t = locked()
    assert t.select(scene(("Right", 0.8)), 0.2) is None
    for i in range(30):
        out = t.select(scene(("Right", 0.8)), 0.3 + i / 30)
    assert out is not None


def test_same_side_twice_is_refused():
    t = locked()
    assert t.select(scene(("Right", 0.3), ("Right", 0.8)), 0.2) is None and "NIEJEDNOZNACZNA" in t.message


# --- 486: profil operatora ---


def test_operator_profile_keeps_hand_and_reads_old_format(tmp_path):
    old, new = tmp_path / "stary.json", tmp_path / "nowy.json"
    corners = [[0.2, 0.2], [0.8, 0.8]]
    save_profile(old, corners)
    save_profile(new, corners, "left")
    assert load_operator(old).hand is None and load_operator(new).hand == "left"
    np.testing.assert_allclose(load_profile(new), corners)
    with pytest.raises(ValueError):
        save_profile(tmp_path / "x.json", corners, "auto")
    assert not (tmp_path / "x.json").exists()


@pytest.mark.parametrize(
    "change",
    [
        {"hand": "auto"},
        {"version": 2},
        {"hand": None},
        {"hand": ["left"]},
        {"zone": [[0, 0], [0, 0]]},
        {"extra": 1},
    ],
)
def test_bad_operator_profile(tmp_path, change):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"version": 1, "hand": "left", "zone": [[0.2, 0.2], [0.8, 0.8]], **change}))
    with pytest.raises(ValueError, match="Niepoprawny profil"):
        load_operator(path)


# --- 488: martwa strefa ---


def test_deadband_follows_noise():
    rng = np.random.default_rng(1)
    d = NoiseDeadband(0.5, 5)
    quiet = [d.update([90 + v]) and d.width[0] for v in rng.normal(0, 0.05, 60)]
    loud = [d.update([90 + v]) and d.width[0] for v in rng.normal(0, 0.8, 60)]
    assert quiet[-1] == 0.5 and 1.2 < np.mean(loud[30:]) < 3.6
    for v in range(60):
        d.update([90 + v])
    assert d.width == [0.5]  # równy ruch nie jest szumem


def test_adaptive_deadband_is_still_at_rest_and_does_not_jump():
    noisy = 90 + np.random.default_rng(2).normal(0, 0.8, 300)
    noisy[150:] += np.linspace(0, 40, 150)
    d = NoiseDeadband(0.5, 5)
    out = np.array([d.update([v])[0] for v in noisy])
    travel = [np.sum(np.abs(np.diff(v[60:150]))) for v in (out, noisy)]
    assert travel[0] < travel[1] / 10  # polecenia w spoczynku prawie się nie zmieniają
    assert np.max(np.abs(np.diff(out))) <= np.max(np.abs(np.diff(noisy)))
    assert out[-1] == pytest.approx(130, abs=5)


# --- 489: filtry ---


@pytest.mark.parametrize("f", [OneEuroFilter(), KalmanFilter()])
def test_filters_settle_and_reset(f):
    assert f.update([10, 20], 0.03) == [10, 20]
    for _ in range(300):
        out = f.update([50, 20], 0.03)
    np.testing.assert_allclose(out, [50, 20], atol=0.1)
    with pytest.raises(ValueError, match="Niezgodna"):
        f.update([1], 0.03)
    f.reset()
    assert f.update([1], 0.03) == [1]


@pytest.mark.parametrize("bad", [dict(min_cutoff_hz=0), dict(beta=-1), dict(derivative_hz=float("nan"))])
def test_bad_filter_settings(bad):
    with pytest.raises(ValueError):
        OneEuroFilter(**bad)


@pytest.mark.parametrize("kind", ["ema", "one_euro", "kalman"])
def test_report_reduces_noise(kind):
    row = filter_report.score(replace(CFG.filter, kind=kind), 1.0, seeds=2)
    assert 0 < row["drzenie_deg"] < 0.9 and 0 <= row["opoznienie_wolny_ms"] < 200


def test_lag_measures_a_known_shift():
    times = np.arange(300) / 30
    wave = np.sin(times)
    assert filter_report.lag(times, wave, np.sin(times - 0.1)) == pytest.approx(100, abs=4)


def test_report_from_recording(capsys, tmp_path):
    path, out = tmp_path / "dlon.npz", tmp_path / "raport.csv"
    frames = np.repeat(SAMPLE[:1], 90, axis=0)
    frames[:, :, 0] += 0.1 * np.sin(np.arange(90) / 10)[:, None]
    np.savez(path, frames=frames, times=np.arange(90) / 30)
    assert filter_report.main([str(path), "--csv", str(out)]) == 0
    assert "Kalman" in capsys.readouterr().out and len(out.read_text("utf-8-sig").splitlines()) == 5


def test_gripper_bypasses_every_filter():
    for kind in ("ema", "one_euro", "kalman"):
        f = AngleFilter.from_config(
            replace(CFG, filter=replace(CFG.filter, kind=kind, adaptive_deadband=True))
        )
        f.update([90] * 5 + [40])
        assert f.update([90] * 5 + [100])[5] == 100
    assert type(smoother(CFG.filter)).__name__ == "EMAFilter"


# --- 490: powrót po przerwie ---


def test_recovery_limits_speed_until_it_catches_up():
    r = Recovery(60)
    assert r.update([10] * 6, 1 / 30) == [10] * 6
    r.start()
    path = [10.0]
    while r.active:
        path.append(r.update([50] * 5 + [90], 1 / 30)[0])
    assert max(np.diff(path)) <= 2 + 1e-9 and path[-1] == pytest.approx(50, abs=0.5) and len(path) == 21
    assert r.update([80] * 6, 1 / 30) == [80] * 6
    r.start([0] * 6)
    assert r.update([80] * 6, 5)[0] == pytest.approx(6)  # długa przerwa nie daje dużego kroku


def test_no_command_jump_after_lost_hand():
    p = LandmarkProcessor(CFG, use_filter=False)
    far = SAMPLE[0].copy()
    far[:, :2] += 0.25
    first = p.process(SAMPLE[0], 0.0).angles
    p.reset_tracking()
    p.rejoin()
    after = p.process(far, 2.0).angles
    straight = LandmarkProcessor(CFG, use_filter=False).process(far, 2.0).angles
    assert max(abs(a - b) for a, b in zip(straight[:5], first)) > 10
    assert max(abs(a - b) for a, b in zip(after[:5], first)) <= 6 + 1e-9


# --- 492: jedna droga do USB ---


def fake_link(**kw):
    link = Mock(stopped=True, interlock=False, connected=True, last_status=None, pwm_fault=False, **kw)
    link.send_stop.side_effect = lambda: setattr(link, "stopped", True) or True
    link.send_resume.side_effect = lambda: setattr(link, "stopped", False) or True
    link.send_frame.return_value = True
    link.poll_responses.return_value = []
    link.awaiting_operator = False
    link.last_error = None
    return link


def test_only_drive_channel_reaches_usb():
    out = []
    preview, dry = Control(None, dry_run=False, echo=out.append), Control(None, dry_run=True, echo=out.append)
    assert preview.channel is Channel.PREVIEW and not preview.send("<1>") and out == []
    assert dry.send("<1>") and out == ["<1>"]
    link = fake_link()
    drive = Control(link, dry_run=False)
    assert drive.stopped and not drive.send("<1>")
    drive.resume()
    assert drive.send("<1>", [1]) and drive.sent == [1]
    link.connected = False
    assert not drive.send("<2>")
    link.connected, link.stopped = True, True  # STOP zgłoszony przez samo połączenie
    assert not drive.send("<2>")
    link.send_frame.assert_called_once_with("<1>")


def test_interlock_and_change_never_resume():
    link, done = fake_link(), []
    drive = Control(link, dry_run=False)
    drive.resume()
    assert not drive.change(lambda: done.append(1)) and not done
    link.interlock = True
    drive.follow()
    assert drive.stopped and drive.change(lambda: done.append(1)) and done == [1]
    assert drive.stopped and link.send_resume.call_count == 1


def test_live_loop_has_no_other_way_to_send():
    tree = ast.parse(Path("host/runtime/live.py").read_text(encoding="utf-8"))
    used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not used & {"send_frame", "send_angles", "send_resume", "send_home"}


# --- cała pętla kamery ---


class Desk:
    """Pętla run_live z atrapą kamery, modelu dłoni i portu. steps to lista (dłonie, polecenie)."""

    def __init__(self, monkeypatch, tmp_path, steps, link=None, **kw):
        import cv2

        from host.runtime import live

        mp = Mock()
        monkeypatch.setitem(__import__("sys").modules, "mediapipe", mp)
        model = tmp_path / "model.task"
        model.write_bytes(b"x")
        self.now = 0.0
        monkeypatch.setattr(live.time, "monotonic", lambda: self.now)
        monkeypatch.setattr("host.runtime.control.time.monotonic", lambda: self.now)
        cap = Mock()
        rng = np.random.default_rng(0)
        cap.read.side_effect = lambda: (True, rng.integers(0, 255, (120, 160, 3), np.uint8))
        monkeypatch.setattr(live, "_open_camera", lambda *_: cap)
        self.rows, self.steps, self.i = [], steps, -1

        class Fake:
            gestures = False
            waypoints = Mock()
            halt = quit = Mock(is_set=lambda: False)
            notice = ""
            saved = False
            latest = None

            def command(_):
                if self.i >= 0:
                    self.rows.append((*_.latest[1:5], _.notice, _.latest))
                self.i += 1
                self.now += 1 / 30
                return steps[self.i][1] if self.i < len(steps) else "quit"

        detector = mp.tasks.vision.HandLandmarker.create_from_options.return_value
        detector.detect_for_video.side_effect = lambda *_: steps[min(self.i, len(steps) - 1)][0]
        self.session = Fake()
        assert cv2 is not None
        live.run_live(CFG, model_path=model, serial_link=link, session=self.session, status_hz=0, **kw)


def real(dx=0.0, side="Right"):
    points = [Obj(x=x + dx, y=y, z=z) for x, y, z in SAMPLE[0]]
    return Obj(hand_landmarks=[points], handedness=[[Obj(category_name=side, score=0.95)]])


NONE = Obj(hand_landmarks=[], handedness=[])


def sent(link):
    return [[float(v) for v in c.args[0].strip("<>Q").split(",")] for c in link.send_frame.call_args_list]


def test_resume_starts_from_the_arm(monkeypatch, tmp_path):
    link = fake_link()
    pose = [30, 60, 60, 60, 60, 90]
    link.last_status = Obj(angles=pose, timestamp=0.0, fsr=0)
    steps = [(real(), None)] * 8 + [(real(), "resume")] + [(real(), None)] * 15
    Desk(monkeypatch, tmp_path, steps, link)
    frames = sent(link)
    assert frames and max(abs(a - b) for a, b in zip(frames[0][:5], pose)) <= 6.1
    assert np.max(np.abs(np.diff(np.array(frames)[:, :5], axis=0))) <= 6.1


def test_operator_change_in_pause_does_not_move(monkeypatch, tmp_path):
    link = fake_link()
    new = Operator(np.array([[0.1, 0.1], [0.9, 0.9]]), "left")
    steps = [(real(), None)] * 6 + [(real(), "resume"), (real(), None), (real(), new), (real(), None)]
    steps += [(real(), "stop"), (real(), new)] + [(real(side="Left"), None)] * 20
    desk = Desk(monkeypatch, tmp_path, steps, link)
    refused = desk.rows[8]
    assert "Najpierw STOP" in refused[4] and refused[3] is False
    before = len([r for r in desk.rows[:10] if not r[3]])
    assert before and all(r[3] for r in desk.rows[10:])
    assert link.send_resume.call_count == 1 and len(sent(link)) <= before
    assert desk.session.notice == "" and desk.rows[-1][5][5] == "LEWA"


def test_preview_measures_latency_and_touches_no_port(monkeypatch, tmp_path):
    latency = HandLatency()
    desk = Desk(monkeypatch, tmp_path, [(real(), None)] * 10 + [(NONE, None)], latency=latency)
    report = latency.report()
    assert set(report) == {"dłoń", "kąty"} and report["kąty"]["n"] == 7
    assert desk.rows[8][5].timing is latency.rows[-2] and desk.rows[-1][5].timing is None


def test_calibration_saves_the_hand(monkeypatch, tmp_path):
    path = tmp_path / "ola.json"
    steps = [(real(-0.3, "Left"), None)] * 5 + [(real(-0.3, "Left"), "1")]
    low = real(0.0, "Left")
    for p in low.hand_landmarks[0]:
        p.y += 0.3
    steps += [(NONE, None)] * 20 + [(low, None)] * 5 + [(low, "2")]
    Desk(monkeypatch, tmp_path, steps, calibrate=path)
    assert load_operator(path).hand == "left"


# --- 485 ---


def test_latency_report_and_csv(tmp_path):
    latency = HandLatency()
    assert "Brak" in str(latency)
    for i in range(1, 101):
        f = Frame(0)
        f.mark("dłoń", i * 1_000_000)
        f.mark("kąty", i * 1_000_000 + 500_000)
        if i % 2:
            f.mark("model", 200_000_000)
        latency.add(f)
    r = latency.report()
    assert r["dłoń"]["p50"] == pytest.approx(50.5) and r["dłoń"]["max"] == 100 and r["model"]["n"] == 50
    assert "USB" not in r and "model 200/200 ms" in str(latency)
    path = tmp_path / "op.csv"
    latency.save(path)
    lines = path.read_text("utf-8-sig").splitlines()
    assert len(lines) == 101 and lines[2] == "0;2.000;2.500;;"
    with pytest.raises(ValueError):
        f.mark("USB", 1)


@pytest.mark.parametrize(
    "args",
    [
        ["--latency", "x.txt"],
        ["--latency", "x.csv", "--replay", "a.npz"],
        ["--no-filter", "--filter", "kalman"],
    ],
)
def test_cli_rejects_bad_options(args, monkeypatch):
    monkeypatch.setattr("host.main.SerialLink.connect", lambda *a, **k: pytest.fail("USB"))
    with pytest.raises(SystemExit) as exc:
        main(args)
    assert exc.value.code == 2


def test_cli_passes_profile_hand(monkeypatch, tmp_path):
    path, seen = tmp_path / "p.json", {}
    save_profile(path, [[0.2, 0.2], [0.8, 0.8]], "left")
    monkeypatch.setattr("host.main.run_live", lambda cfg, **kw: seen.update(kw, cfg=cfg))
    main(["--dry-run", "--profile", str(path), "--filter", "one_euro", "--adaptive-deadband"])
    assert (
        seen["hand"] == "left"
        and seen["cfg"].filter.kind == "one_euro"
        and seen["cfg"].filter.adaptive_deadband
    )
    main(["--dry-run", "--profile", str(path), "--hand", "right"])
    assert seen["hand"] == "right"

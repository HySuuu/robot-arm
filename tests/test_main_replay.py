from pathlib import Path
import re

import numpy as np
import pytest

from host.config import load_config
from host.main import (
    format_frame,
    load_recorded_landmarks,
    main,
    resolve_model_path,
    run_replay,
    save_recorded_landmarks,
)

FRAME_RE = re.compile(r"^<(\d+),(\d+),(\d+),(\d+),(\d+),(\d+)>$")


def _make_hand(
    x_wrist: float = 0.5,
    y_wrist: float = 0.7,
    scale_len: float = 0.15,
    fingers_open: bool = True,
) -> np.ndarray:
    lm = np.zeros((21, 3), dtype=np.float32)
    lm[0] = [x_wrist, y_wrist, 0.0]
    lm[9] = [x_wrist, y_wrist - scale_len, 0.0]
    lm[5] = [x_wrist - scale_len * 0.35, y_wrist - scale_len * 0.85, 0.0]
    lm[17] = [x_wrist + scale_len * 0.35, y_wrist - scale_len * 0.85, 0.0]
    for pip_idx, tip_idx in ((6, 8), (10, 12), (14, 16), (18, 20)):
        lm[pip_idx] = [x_wrist, y_wrist - scale_len * 1.1, 0.0]
        tip_mult = 2.0 if fingers_open else 0.9
        lm[tip_idx] = [x_wrist, y_wrist - scale_len * tip_mult, 0.0]
    return lm


def _parse_frame(pkt: str) -> list[int]:
    m = FRAME_RE.match(pkt)
    assert m is not None, f"Nieprawidłowy format ramki: {pkt}"
    return [int(g) for g in m.groups()]


def test_format_frame_default_and_per_channel_limits():
    assert format_frame([-5, 90.4, 90.6, 185, 0, 180]) == "<0,90,91,180,0,180>"

    cfg = load_config()
    assert (
        format_frame([-10, 5, 160, 190, -3, 180], limits=cfg.joint_limits)
        == "<0,15,135,180,0,171>"
    )
    with pytest.raises(ValueError):
        format_frame([90, 90], limits=cfg.joint_limits)


def test_save_and_load_recorded_landmarks_roundtrip(tmp_path: Path):
    frames = [_make_hand(x_wrist=0.3 + i * 0.05) for i in range(5)]
    out_path = tmp_path / "rec.npy"
    save_recorded_landmarks(frames, out_path)

    loaded = load_recorded_landmarks(out_path)
    assert loaded.shape == (5, 21, 3)
    assert loaded.dtype == np.float32
    assert np.allclose(loaded[0], frames[0])

    bad_path = tmp_path / "bad.npy"
    np.save(bad_path, np.zeros((4, 20, 3), dtype=np.float32))
    with pytest.raises(ValueError):
        load_recorded_landmarks(bad_path)


def test_replay_headless_smoothing_limits_and_gripper(tmp_path: Path):
    cfg = load_config()
    # 12 klatek z lekkim szumem pozycji i zmianą gestu na pięść od klatki 4
    rng = np.random.default_rng(42)
    frames = []
    for i in range(12):
        jitter_x = float(rng.normal(0.0, 0.02))
        jitter_y = float(rng.normal(0.0, 0.02))
        lm = _make_hand(
            x_wrist=0.5 + jitter_x,
            y_wrist=0.5 + jitter_y,
            scale_len=0.16,
            fingers_open=(i < 4),
        )
        frames.append(lm)

    rec_path = tmp_path / "traj.npy"
    save_recorded_landmarks(frames, rec_path)

    res_filtered = run_replay(rec_path, cfg, dry_run=False, use_filter=True, no_gui=True)
    res_raw = run_replay(rec_path, cfg, dry_run=False, use_filter=False, no_gui=True)

    assert len(res_filtered) == 12
    assert len(res_raw) == 12

    for r in res_filtered:
        vals = _parse_frame(r.packet)
        for v, joint in zip(vals, cfg.joints):
            assert joint.min_deg <= v <= joint.max_deg

    # Filtr EMA + deadband zmniejsza sumaryczną zmienność (drgania) podstawy
    tv_filtered = sum(
        abs(res_filtered[i].angles[0] - res_filtered[i - 1].angles[0]) for i in range(1, 12)
    )
    tv_raw = sum(
        abs(res_raw[i].angles[0] - res_raw[i - 1].angles[0]) for i in range(1, 12)
    )
    assert tv_filtered < tv_raw

    # Chwytak przełącza się po 5 kolejnych klatkach pięści (klatki 4..8 -> zamknięty w klatce 8)
    assert res_filtered[7].grip_mm == pytest.approx(90.0)
    assert res_filtered[8].grip_mm == pytest.approx(5.0)
    assert _parse_frame(res_filtered[8].packet)[5] == 9


def test_cli_main_replay_dry_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    frames = [_make_hand(x_wrist=0.5, y_wrist=0.5) for _ in range(3)]
    rec_path = tmp_path / "cli_rec.npy"
    save_recorded_landmarks(frames, rec_path)
    capsys.readouterr()  # wyczyść log z save_recorded_landmarks

    main(["--replay", str(rec_path), "--no-gui", "--dry-run"])
    lines = [line.strip() for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert len(lines) == 3
    for line in lines:
        _parse_frame(line)


def test_resolve_model_path_finds_existing_and_reports_missing(tmp_path: Path):
    dummy_model = tmp_path / "dummy.task"
    dummy_model.write_bytes(b"test")
    assert resolve_model_path(dummy_model) == dummy_model.resolve()

    with pytest.raises(FileNotFoundError, match="Nie znaleziono modelu MediaPipe"):
        resolve_model_path(tmp_path / "missing.task")


def _install_fake_cv2(monkeypatch: pytest.MonkeyPatch, keys: list[int]) -> None:
    """Podmienia cv2 na atrapę bez okien, z zadaną sekwencją klawiszy."""
    import sys
    import types

    clock = [0.0]
    key_iter = iter(keys)

    def advance(delay):
        clock[0] += delay

    def wait_key(ms):
        advance(ms / 1000)
        return next(key_iter, ord("q"))

    monkeypatch.setattr("host.runtime.replay.time", types.SimpleNamespace(monotonic=lambda: clock[0], sleep=advance))
    fake = types.SimpleNamespace(
        rectangle=lambda *a, **k: None,
        line=lambda *a, **k: None,
        circle=lambda *a, **k: None,
        putText=lambda *a, **k: None,
        imshow=lambda *a, **k: None,
        destroyAllWindows=lambda: None,
        drawMarker=lambda *a, **k: None,
        FONT_HERSHEY_SIMPLEX=0,
        MARKER_CROSS=0,
        waitKey=wait_key,
    )
    monkeypatch.setitem(sys.modules, "cv2", fake)


def test_replay_gui_step_does_not_skip_or_repeat_frames(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    cfg = load_config()
    frames = [_make_hand(x_wrist=0.2 + 0.06 * i) for i in range(8)]
    rec_path = tmp_path / "steps.npy"
    save_recorded_landmarks(frames, rec_path)

    # Klatka 0 -> pauza -> 2x krok -> wznów (bardzo duże FPS) -> wyjście
    _install_fake_cv2(monkeypatch, [ord(" "), ord("n"), ord("n"), ord(" "), 0, 0, ord("q")])
    results = run_replay(rec_path, cfg, use_filter=False, fps=10_000.0)

    shown_x = [round(float(r.raw_angles[0]), 3) for r in results]
    expected = [
        round(float(map_x), 3)
        for map_x in (
            run_replay(rec_path, cfg, use_filter=False, no_gui=True)[i].raw_angles[0]
            for i in range(len(results))
        )
    ]
    # Klatki idą po kolei 0, 1, 2, 3, ... bez pominięć i powtórzeń
    assert shown_x == expected
    assert len(results) >= 4


def test_replay_gui_stops_on_last_frame_until_quit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    cfg = load_config()
    frames = [_make_hand() for _ in range(3)]
    rec_path = tmp_path / "end.npy"
    save_recorded_landmarks(frames, rec_path)

    # Po końcu nagrania kolejne iteracje (klawisz 0) nie przetwarzają nic nowego
    _install_fake_cv2(monkeypatch, [0] * 20 + [ord("q")])
    results = run_replay(rec_path, cfg, fps=10_000.0)
    assert len(results) == 3


def test_save_recorded_landmarks_does_not_overwrite_when_requested(tmp_path: Path):
    out = tmp_path / "rec.npy"
    first = save_recorded_landmarks([_make_hand()], out, overwrite=False)
    second = save_recorded_landmarks([_make_hand(), _make_hand()], out, overwrite=False)
    assert first == out
    assert second is not None and second != out and second.exists()
    assert load_recorded_landmarks(out).shape[0] == 1
    assert load_recorded_landmarks(second).shape[0] == 2


def test_cli_reports_errors_without_traceback(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    with pytest.raises(SystemExit) as exc_info:
        main(["--replay", str(tmp_path / "brak.npy"), "--no-gui", "--dry-run"])
    assert exc_info.value.code == 1
    assert "[BŁĄD]" in capsys.readouterr().err


def test_bundled_sample_recording_replays():
    sample = Path(__file__).resolve().parent / "data" / "przyklad_dlon.npy"
    cfg = load_config()
    results = run_replay(sample, cfg, no_gui=True)
    assert len(results) == load_recorded_landmarks(sample).shape[0]
    grips = {r.grip_mm for r in results}
    # Nagranie zawiera otwartą dłoń i pięść -> chwytak otwiera się i zamyka
    assert grips == {cfg.gripper.open_mm, cfg.gripper.close_mm}


@pytest.mark.parametrize("fps", ["0", "-2", "nan", "inf"])
def test_invalid_rate_before_usb(monkeypatch, fps):
    def forbidden(*args, **kwargs):
        pytest.fail("Nie wolno otwierać portu")

    monkeypatch.setattr("host.main.SerialLink.from_config", forbidden)
    with pytest.raises(SystemExit) as exc:
        main(["--replay", "test.npy", "--replay-fps", fps])
    assert exc.value.code != 0


def test_timed_recording(tmp_path, monkeypatch):
    from types import SimpleNamespace

    clock = [0.0]
    delays = []

    def advance(delay):
        delays.append(delay)
        clock[0] += delay

    monkeypatch.setattr("host.runtime.replay.time", SimpleNamespace(monotonic=lambda: clock[0], sleep=advance))
    recording = tmp_path / "test.npz"
    frames = [_make_hand()] * 3
    save_recorded_landmarks(frames, recording, times=[0, 0.1, 1.6])
    assert len(run_replay(recording, load_config(), no_gui=True, realtime=True)) == 3
    assert delays == pytest.approx([0.1, 1.5])
    with pytest.raises(ValueError):
        save_recorded_landmarks(frames, recording, times=[0, 2, 1])


def test_replay_loop_has_bounded_history(tmp_path, monkeypatch):
    path = tmp_path / "loop.npy"
    save_recorded_landmarks([_make_hand()] * 2, path)
    _install_fake_cv2(monkeypatch, [0] * 30 + [ord("q")])
    assert len(run_replay(path, load_config(), fps=200, loop=True)) == 2


@pytest.mark.parametrize("manual", [False, True])
def test_pause_does_not_cancel_manual_stop(tmp_path, monkeypatch, manual):
    from host.serial_link import SerialLink

    path = tmp_path / "r.npy"
    save_recorded_landmarks([_make_hand()] * 10, path)
    keys = [ord(" ")] + ([ord("s")] if manual else []) + [ord(" "), ord("q")]
    _install_fake_cv2(monkeypatch, keys)
    link = SerialLink(port="COM1")
    commands = []
    link.connected = True
    monkeypatch.setattr(link, "_write_line", lambda cmd: commands.append(cmd) or True)
    monkeypatch.setattr(link, "poll_responses", list)
    run_replay(path, load_config(), serial_link=link, dry_run=False)
    assert commands.count("<S>") == 1
    assert ("<R>" in commands) == (not manual)
    assert link.stopped == manual


def test_camera_loss_requests_stop():
    from unittest.mock import Mock

    from host.vision.camera import _read_camera

    old, cv2, link = Mock(), Mock(), Mock()
    old.read.return_value = (False, None)
    new = cv2.VideoCapture.return_value
    new.read.return_value = (True, "obraz")
    assert _read_camera(old, cv2, 0, load_config(), link) == (new, "obraz", True)
    link.send_stop.assert_called_once()
    old.release.assert_called_once()
    new.read.return_value = (False, None)
    with pytest.raises(RuntimeError):
        _read_camera(old, cv2, 0, load_config(), link)
    new.release.assert_called_once()


def test_single_camera_error_is_retried():
    from unittest.mock import Mock

    from host.vision.camera import _read_camera

    cap, link = Mock(), Mock()
    cap.read.side_effect = [(False, None), (True, "obraz")]
    assert _read_camera(cap, Mock(), 0, load_config(), link) == (cap, "obraz", False)
    link.send_stop.assert_not_called()


def test_gap_breaks_sequence(tmp_path):
    path = tmp_path / "gap.npz"
    cfg = load_config()
    count = cfg.gripper.hold_frames
    frames = [_make_hand(fingers_open=False)] * count
    times = [i / 30 for i in range(count)]
    save_recorded_landmarks(frames, path, times=times)
    continuous = run_replay(path, cfg, no_gui=True)
    save_recorded_landmarks(frames, path, times=times, gaps=[False] * (count - 1) + [True])
    interrupted = run_replay(path, cfg, no_gui=True)
    assert continuous[-1].grip_mm != interrupted[-1].grip_mm


def test_replay_rate_limit(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock

    path = tmp_path / "fast.npy"
    save_recorded_landmarks([_make_hand()] * 50, path)
    cfg = load_config()
    now = [0.0]
    sent = []

    def advance(delay):
        now[0] += delay

    monkeypatch.setattr("host.runtime.replay.time", SimpleNamespace(monotonic=lambda: now[0], sleep=advance))
    link = Mock(connected=True, stopped=False)
    link.poll_responses.return_value = []
    link.send_frame.side_effect = lambda _: sent.append(now[0]) or True
    run_replay(path, cfg, no_gui=True, dry_run=False, serial_link=link, fps=500)
    assert 2 <= len(sent) < 50
    assert min(np.diff(sent)) >= 1 / cfg.serial.send_hz - 1e-10


def test_stop_freezes_replay(tmp_path, monkeypatch):
    path = tmp_path / "r.npy"
    save_recorded_landmarks([_make_hand()] * 10, path)
    _install_fake_cv2(monkeypatch, [ord("s"), *([0] * 20), ord("q")])
    assert len(run_replay(path, load_config(), fps=30)) == 1


def test_bad_archive(tmp_path):
    path = tmp_path / "bad.npz"
    path.write_bytes(b"PK\x03\x04broken")
    with pytest.raises(ValueError, match="Uszkodzone"):
        run_replay(path, load_config(), no_gui=True)


def test_failed_save_preserves_previous_file(tmp_path, monkeypatch):
    path = tmp_path / "previous.npy"
    path.write_bytes(b"old")

    def fail(*args):
        raise OSError("Brak miejsca")

    monkeypatch.setattr(np, "save", fail)
    with pytest.raises(OSError):
        save_recorded_landmarks([_make_hand()], path)
    assert path.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [path]

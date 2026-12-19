"""Główny program na laptopie: wizja MediaPipe, filtrowanie, serial i odtwarzanie .npy/.npz."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
import logging
from logging.handlers import RotatingFileHandler
import math
from pathlib import Path
import sys
import time

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from host.camera import _open_camera, _read_camera
from host.config import DEFAULT_CONFIG_PATH, AppConfig, load_config
from host.filters import AngleFilter
from host.hud import _draw_active_zone, _draw_landmarks, _draw_serial_hud
from host.ik import IKResult, map_hand_to_angles_ik, render_arm_2d_view
from host.mapping import GripperCmd, RollTracker, map_hand_to_angles
from host.recording import _recording, save_recorded_landmarks
from host.recording import load_recorded_landmarks as load_recorded_landmarks
from host.serial_link import SerialLink
from host.tracking import HandTracker, WristControl, load_profile, save_profile

MODEL_DOWNLOAD_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/latest/hand_landmarker.task"
)
REPO_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class ProcessResult:
    raw_angles: list[float]
    angles: list[float]
    grip_mm: float
    scale: float
    packet: str
    ik: IKResult | None = None


def format_frame(
    angles: Sequence[float],
    limits: Sequence[tuple[float, float]] | None = None,
) -> str:
    """Formatuje 6 kątów jako ramkę ``<a0,a1,a2,a3,a4,a5>`` z przycięciem do limitów."""
    if limits is not None:
        if len(angles) != len(limits):
            raise ValueError(
                f"Liczba kątów ({len(angles)}) różni się od liczby limitów ({len(limits)})."
            )
        clamped = [
            int(max(0, min(180, round(max(lo, min(hi, float(a)))))))
            for a, (lo, hi) in zip(angles, limits)
        ]
    else:
        clamped = [int(max(0, min(180, round(float(a))))) for a in angles]
    return "<" + ",".join(str(x) for x in clamped) + ">"


def resolve_model_path(model_path: str | Path) -> Path:
    """Znajduje plik modelu względem bieżącego katalogu lub katalogu głównego repozytorium."""
    candidate = Path(model_path)
    if candidate.is_file():
        return candidate.resolve()
    if not candidate.is_absolute():
        repo_candidate = REPO_ROOT / candidate
        if repo_candidate.is_file():
            return repo_candidate.resolve()
    raise FileNotFoundError(
        f"Nie znaleziono modelu MediaPipe: '{model_path}'.\n"
        f"Pobierz go poleceniem:\n"
        f"  curl -L -o models/hand_landmarker.task {MODEL_DOWNLOAD_URL}"
    )


class LandmarkProcessor:
    """Wspólny potok przetwarzania dłoni dla kamery na żywo i odtwarzania .npy/.npz."""

    def __init__(
        self,
        cfg: AppConfig,
        use_filter: bool = True,
        *,
        use_ik: bool = False,
        keep_level: bool | None = None,
    ) -> None:
        self.cfg = cfg
        self.use_filter = use_filter
        self.use_ik = use_ik
        self.keep_level = keep_level
        self.gripper = GripperCmd.from_config(cfg.gripper)
        self.angle_filter = AngleFilter.from_config(cfg) if use_filter else None
        self.roll_tracker = RollTracker()

    def set_ik(self, enabled: bool) -> None:
        if self.use_ik != enabled:
            self.use_ik = enabled
            self.reset_filter()

    def reset_filter(self) -> None:
        if self.angle_filter is not None:
            self.angle_filter.reset()

    def reset_tracking(self) -> None:
        """Reset po ponownym wykryciu dłoni: filtr, ciągłość obrotu i licznik gestu."""
        self.reset_filter()
        self.roll_tracker.reset()
        self.gripper.reset_candidate()

    def reset_all(self) -> None:
        self.reset_filter()
        self.roll_tracker.reset()
        self.gripper.reset()

    def process(self, lm: np.ndarray) -> ProcessResult:
        ik_res: IKResult | None = None
        if self.use_ik:
            raw_angles, grip_mm, scale, ik_res = map_hand_to_angles_ik(
                lm,
                self.gripper,
                config=self.cfg,
                keep_level=self.keep_level,
                roll_tracker=self.roll_tracker,
            )
        else:
            raw_angles, grip_mm, scale = map_hand_to_angles(
                lm, self.gripper, config=self.cfg, roll_tracker=self.roll_tracker
            )
        if self.angle_filter is not None:
            angles = self.angle_filter.update(raw_angles)
        else:
            angles = self.cfg.clamp_angles(raw_angles)
        packet = format_frame(angles, limits=self.cfg.joint_limits)
        return ProcessResult(
            raw_angles=raw_angles,
            angles=angles,
            grip_mm=grip_mm,
            scale=scale,
            packet=packet,
            ik=ik_res,
        )


def _poll_serial_events(serial_link: SerialLink | None) -> None:
    if serial_link is None or not serial_link.connected:
        return
    for ev in serial_link.poll_responses():
        if ev.kind == "pos" and ev.status is not None:
            logging.info("POS %s FSR=%s", ev.status.angles, ev.status.fsr)
        if ev.kind == "error":
            logging.error("Arduino: %s", ev.raw)
            print(f"[SERIAL] Arduino odrzuciło ramkę: {ev.raw}")


def _maintain_serial(serial_link: SerialLink | None) -> None:
    """Odbiera odpowiedzi z Arduino, a po utracie portu próbuje połączyć się ponownie."""
    if serial_link is None:
        return
    if serial_link.pwm_fault:
        return
    if not serial_link.connected:
        if serial_link.ever_connected and not serial_link.lost_reported:
            print(f"[SERIAL] Utracono połączenie: {serial_link.last_error}. Próbuję ponownie co 2 s...")
            logging.warning("Utracono port: %s", serial_link.last_error)
            serial_link.lost_reported = True
        if serial_link.try_reconnect():
            print(f"[SERIAL] Połączono ponownie z {serial_link.port_name}.")
            logging.info("Odzyskano port %s", serial_link.port_name)
            serial_link.lost_reported = False
        return
    _poll_serial_events(serial_link)


def _toggle_stop(serial_link: SerialLink | None, stopped: bool, *, dry_run: bool) -> bool:
    """Przełącza STOP (<S>) / wznów (<R>) i zwraca nowy stan."""
    if serial_link is not None:
        if serial_link.stopped:
            serial_link.send_resume()
        else:
            serial_link.send_stop()
        stopped = serial_link.stopped
    else:
        stopped = not stopped
        if dry_run:
            print("<S>" if stopped else "<R>")
    logging.info("Żądanie STOP: %s", stopped)
    return stopped


def _fps(value):
    if not math.isfinite(value) or value <= 0 or not math.isfinite(1.0 / value):
        raise ValueError("FPS musi być dodatnią, skończoną liczbą.")
    return value


def _send_simple(serial_link: SerialLink | None, cmd: str, *, dry_run: bool) -> None:
    """Wysyła komendę <H> lub <P> (albo wypisuje ją w trybie --dry-run)."""
    if serial_link is not None and serial_link.connected:
        if cmd == "<H>":
            serial_link.send_home()
        else:
            serial_link.request_status()
    elif dry_run:
        print(cmd)


def _check_headless(link):
    _poll_serial_events(link)
    if not link.connected or link.stopped:
        raise RuntimeError("Przerwano odtwarzanie po utracie portu lub STOP.")


def run_replay(
    replay_path: str | Path,
    cfg: AppConfig,
    *,
    dry_run: bool = False,
    use_filter: bool = True,
    use_ik: bool = False,
    keep_level: bool | None = None,
    viz_2d: bool = False,
    viz_3d: bool = False,
    recording_data=None,
    fps: float | None = None,
    loop: bool = False,
    no_gui: bool = False,
    realtime: bool = False,
    serial_link: SerialLink | None = None,
    status_hz: float = 4.0,
) -> list[ProcessResult]:
    """Odtwarza nagrane punkty dłoni z pliku .npy/.npz przez ten sam potok mapowania i filtrów."""
    frames, stamps, gaps = _recording(replay_path) if recording_data is None else recording_data
    processor = LandmarkProcessor(
        cfg, use_filter=use_filter, use_ik=use_ik, keep_level=keep_level
    )
    target_fps = float(fps if fps is not None else cfg.camera.fps)
    frame_dt = 1.0 / _fps(target_fps)
    min_dt = 1.0 / _fps(cfg.serial.send_hz) if serial_link is not None else 0.0

    def interval(i):
        if stamps is not None and fps is None and i:
            return float(stamps[i] - stamps[i - 1])
        return frame_dt

    def process(i):
        if gaps is not None and gaps[i]:
            processor.gripper.reset_candidate()
        if stamps is not None and i and stamps[i] - stamps[i - 1] >= cfg.filter.reset_after_lost_s:
            processor.reset_tracking()
        return processor.process(frames[i])

    last_tx = -math.inf

    def transmit(packet, period, final=False):
        nonlocal last_tx
        if serial_link is None or not serial_link.connected or serial_link.stopped:
            return
        remaining = min_dt - (time.monotonic() - last_tx)
        if remaining > 0:
            if not final and period < min_dt:
                return
            time.sleep(remaining)
        if serial_link.send_frame(packet):
            last_tx = time.monotonic()
        elif no_gui:
            raise RuntimeError("Przerwano replay po błędzie zapisu USB.")

    status_interval = (1.0 / status_hz) if status_hz > 0 else 0.0
    last_status_req = 0.0
    results: list[ProcessResult] = []

    if no_gui:
        if serial_link is not None and not realtime:
            # Bez zachowania tempa cała trajektoria trafiłaby do ramienia w kilka milisekund
            print("[REPLAY] Port szeregowy aktywny – włączam odtwarzanie w czasie rzeczywistym.")
            realtime = True
        deadline = time.monotonic()
        for i in range(len(frames)):
            if realtime and i:
                deadline += interval(i)
                while (remaining := deadline - time.monotonic()) > 0:
                    time.sleep(min(remaining, 0.05) if serial_link is not None else remaining)
                    if serial_link is not None:
                        _check_headless(serial_link)
                deadline = time.monotonic()
            if serial_link is not None:
                _check_headless(serial_link)
            res = process(i)
            results.append(res)
            if dry_run:
                print(res.packet)
            elif serial_link is not None and serial_link.connected and not serial_link.stopped:
                transmit(res.packet, interval(i), i == len(frames) - 1)
            if realtime and frame_dt > 0:
                now_mono = time.monotonic()
                if (
                    serial_link is not None
                    and serial_link.connected
                    and status_interval > 0
                    and (now_mono - last_status_req) >= status_interval
                ):
                    last_status_req = now_mono
                    serial_link.request_status()

        if serial_link is not None:
            _check_headless(serial_link)
        return results

    import cv2

    idx = 0  # indeks NASTĘPNEJ klatki do pokazania
    total = int(frames.shape[0])
    paused = False
    finished = False
    step_once = False
    stopped = bool(serial_link and serial_link.stopped)
    redraw = False
    next_frame_time = time.monotonic()
    rate_text = "czas nagrania" if stamps is not None and fps is None else f"{target_fps:.0f} FPS"
    last_res: ProcessResult | None = None
    last_lm: np.ndarray | None = None
    shown_idx = 0

    def draw() -> None:
        if last_res is None or last_lm is None:
            return
        canvas = np.zeros((cfg.camera.height, cfg.camera.width, 3), dtype=np.uint8)
        _draw_active_zone(canvas, cfg)
        _draw_landmarks(canvas, last_lm)

        flt_tag = "FILTR:ON" if use_filter else "FILTR:OFF"
        ik_tag = " | IK" if processor.use_ik else ""
        if finished:
            pause_tag = " | KONIEC (r: od nowa)"
        elif paused:
            pause_tag = " | PAUZA"
        else:
            pause_tag = ""
        cv2.putText(
            canvas,
            f"REPLAY {shown_idx + 1}/{total} | {rate_text} | {flt_tag}{ik_tag}{pause_tag}",
            (12, 26),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.56,
            (0, 255, 0),
            2,
        )
        cv2.putText(
            canvas,
            f"{last_res.packet} | grip={last_res.grip_mm:.1f}mm | s={last_res.scale:.2f}",
            (12, 52),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (255, 255, 0),
            1,
        )
        _draw_serial_hud(canvas, cfg, serial_link, dry_run=dry_run, stopped=stopped)
        cv2.putText(
            canvas,
            "Spacja: pauza | n: krok | i: IK | s: STOP | h: dom | p: status | r: restart | q: wyjscie",
            (12, cfg.camera.height - 14),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.39,
            (180, 180, 180),
            1,
        )
        cv2.imshow("podglad (replay)", canvas)
        if viz_3d:
            from host.scene import render
            cv2.imshow("ramie 3D", render(last_res.angles, cfg))
        if viz_2d:
            arm_img = render_arm_2d_view(
                last_res.angles, cfg, ik=last_res.ik, grip_mm=last_res.grip_mm
            )
            cv2.imshow("ramie 2D", arm_img)

    try:
        while True:
            now = time.monotonic()
            _maintain_serial(serial_link)
            if serial_link is not None and serial_link.interlock is True:
                stopped = True
            if (
                serial_link is not None
                and serial_link.connected
                and status_interval > 0
                and (now - last_status_req) >= status_interval
            ):
                last_status_req = now
                serial_link.request_status()

            should_advance = not finished and (
                last_res is None
                or step_once
                or (not paused and not stopped and now >= next_frame_time)
            )
            if should_advance:
                last_lm = frames[idx]
                shown_idx = idx
                last_res = process(idx)
                if len(results) < total:
                    results.append(last_res)
                if dry_run and not stopped:
                    print(last_res.packet)
                elif serial_link is not None and serial_link.connected and not stopped:
                    transmit(last_res.packet, interval(idx), idx == total - 1)
                next_frame_time = now
                step_once = False
                idx += 1
                if idx >= total:
                    if loop:
                        idx = 0
                        processor.reset_all()
                    else:
                        finished = True
                if not finished:
                    next_frame_time += interval(idx)
                redraw = True

            if redraw or (serial_link is not None and (paused or finished or stopped)):
                draw()
                redraw = False

            key = cv2.waitKey(10) & 0xFF
            if key in (ord("q"), 27):
                break
            elif key == ord(" "):
                if not finished:
                    paused = not paused
                    if not paused:
                        next_frame_time = time.monotonic() + interval(idx)
                    redraw = True
            elif key == ord("n"):
                if not finished:
                    paused = True
                    step_once = True
            elif key == ord("r"):
                idx = 0
                results.clear()
                processor.reset_all()
                last_res = None
                finished = False
            elif key == ord("i"):
                processor.set_ik(not processor.use_ik)
                redraw = True
            elif key == ord("s"):
                if not stopped or serial_link is None or serial_link.connected:
                    stopped = not stopped
                    if not stopped and not finished:
                        next_frame_time = time.monotonic() + interval(idx)
                redraw = True
            elif key == ord("h"):
                _send_simple(serial_link, "<H>", dry_run=dry_run)
            elif key == ord("p"):
                _send_simple(serial_link, "<P>", dry_run=dry_run)
            # Krok na pauzie zmienia tylko podgląd. Ręczny STOP ma pierwszeństwo.
            if serial_link is not None:
                if serial_link.interlock is True and (key != ord("s") or paused or not serial_link.connected):
                    stopped = True
                hold = stopped or paused
                if hold != serial_link.stopped:
                    logging.info("Replay, żądanie STOP: %s", hold)
                if hold and not serial_link.stopped:
                    serial_link.send_stop()
                elif not hold and serial_link.stopped:
                    if not serial_link.send_resume():
                        stopped = True
    finally:
        cv2.destroyAllWindows()

    return results


def run_live(
    cfg: AppConfig,
    *,
    session=None,
    hand="auto",
    profile=None,
    calibrate=None,
    sensitivity=1.0,
    dry_run: bool = False,
    model_path: str | None = None,
    cam_index: int | None = None,
    out_path: str | Path = "tests/recorded_hand.npz",
    use_filter: bool = True,
    use_ik: bool = False,
    keep_level: bool | None = None,
    viz_2d: bool = False,
    viz_3d: bool = False,
    serial_link: SerialLink | None = None,
    status_hz: float = 4.0,
) -> None:
    """Uruchamia podgląd z kamery na żywo z detekcją MediaPipe, serialem i nagrywaniem .npy/.npz."""
    import cv2
    import mediapipe as mp

    eff_model = resolve_model_path(model_path if model_path is not None else cfg.mediapipe.model_path)
    eff_cam = cam_index if cam_index is not None else cfg.camera.index

    opts = mp.tasks.vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=eff_model.read_bytes()),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_hands=2,
        min_hand_detection_confidence=cfg.mediapipe.min_detection_confidence,
        min_hand_presence_confidence=cfg.mediapipe.min_presence_confidence,
        min_tracking_confidence=cfg.mediapipe.min_tracking_confidence,
    )
    landmarker = mp.tasks.vision.HandLandmarker.create_from_options(opts)

    cap = _open_camera(cv2, eff_cam, cfg)
    if not cap.isOpened():
        if serial_link is not None:
            serial_link.send_stop()
        cap.release()
        landmarker.close()
        raise RuntimeError(
            f"Nie można otworzyć kamery o indeksie {eff_cam}. "
            "Sprawdź, czy kamera jest podłączona i nieużywana przez inny program (opcja --cam)."
        )
    processor = LandmarkProcessor(
        cfg, use_filter=use_filter, use_ik=use_ik, keep_level=keep_level
    )
    last_proc: ProcessResult | None = None
    send_interval = 1.0 / cfg.serial.send_hz
    status_interval = (1.0 / status_hz) if status_hz > 0 else 0.0

    t0 = time.monotonic()
    last_ts = -1
    last_send = 0.0
    last_status_req = 0.0
    last_hand_seen: float | None = None
    visible = False
    prev_loop = t0
    fps = 0.0

    stopped = bool(serial_link and serial_link.stopped)
    recording = False
    recorded_frames: list[np.ndarray] = []
    times: list[float] = []
    gaps: list[bool] = []
    missing = False
    recording_start = 0.0
    save_path = Path(out_path)
    tracker = HandTracker(hand, cfg.camera.flip_horizontal, max(0.1, cfg.filter.reset_after_lost_s))
    control = WristControl(cfg, profile, sensitivity)
    corner = None

    try:
        while True:
            action = session.command() if session else None
            if action in ("stop", "quit"):
                stopped = True
                if serial_link:
                    serial_link.send_stop()
                if action == "quit":
                    break
            cap, frame, recovered = _read_camera(cap, cv2, eff_cam, cfg, serial_link)
            if recovered:
                missing = True
                stopped = True
                processor.reset_tracking()
                last_proc = None

            if cfg.camera.flip_horizontal:
                frame = cv2.flip(frame, 1)

            now_mono = time.monotonic()
            dt = now_mono - prev_loop
            prev_loop = now_mono
            if dt > 0:
                inst_fps = 1.0 / dt
                fps = inst_fps if fps == 0.0 else (0.85 * fps + 0.15 * inst_fps)

            _maintain_serial(serial_link)
            if serial_link is not None and serial_link.interlock is True:
                stopped = True
            if (
                serial_link is not None
                and serial_link.connected
                and status_interval > 0
                and (now_mono - last_status_req) >= status_interval
            ):
                last_status_req = now_mono
                serial_link.request_status()

            ts = max(int((now_mono - t0) * 1000), last_ts + 1)
            last_ts = ts

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            res = landmarker.detect_for_video(mp_img, ts)

            height, width = frame.shape[:2]
            corners = (control.source * [width, height]).astype(int)
            cv2.rectangle(frame, tuple(corners[0]), tuple(corners[1]), (90, 160, 90), 1)
            raw = tracker.select(res, now_mono)
            status = tracker.message
            angles_txt = "-"
            if (raw is not None) != visible:
                visible = raw is not None
                logging.info("Dłoń widoczna: %s", visible)
            if raw is not None:
                if (
                    last_hand_seen is not None
                    and (now_mono - last_hand_seen) >= cfg.filter.reset_after_lost_s
                ):
                    processor.reset_tracking()
                last_hand_seen = now_mono

                lm, limited = control.transform(raw)
                if limited:
                    status += " | LIMIT XY"
                if recording:
                    # Dziel długie sesje, nie przechowuj całego pokazu w RAM.
                    if len(recorded_frames) >= 9000:
                        save_recorded_landmarks(recorded_frames, save_path, overwrite=False, times=times, gaps=gaps)
                        recorded_frames.clear()
                        times.clear()
                        gaps.clear()
                        recording_start = now_mono
                    recorded_frames.append(lm.copy())
                    times.append(now_mono - recording_start)
                    gaps.append(missing)
                    missing = False

                _draw_landmarks(frame, raw)

                proc = processor.process(lm)
                last_proc = proc
                angles_txt = f"{proc.packet} | grip={proc.grip_mm:.1f}mm | s={proc.scale:.2f}"


                if session and (session.halt.is_set() or session.quit.is_set()):
                    stopped = True
                    if serial_link and not serial_link.stopped:
                        serial_link.send_stop()
                if (now_mono - last_send) >= send_interval and not stopped:
                    last_send = now_mono
                    if dry_run:
                        print(proc.packet)
                    elif serial_link is not None and serial_link.connected:
                        serial_link.send_frame(proc.packet)
            else:
                missing = True
                # Gest chwytaka liczy się tylko z KOLEJNYCH klatek z widoczną dłonią
                processor.gripper.reset_candidate()

            if control.precise:
                status += " | PRECYZJA"
            if calibrate:
                status += " | 1: LEWY GORNY" if corner is None else " | 2: PRAWY DOLNY"
            rec_txt = f" | REC ({len(recorded_frames)})" if recording else ""
            ik_txt = " | IK" if processor.use_ik else ""
            flt_txt = "" if use_filter else " | NO-FILTER"
            cv2.putText(
                frame,
                f"FPS: {fps:.1f} | {status}{ik_txt}{rec_txt}{flt_txt}",
                (12, 26),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.60,
                (0, 255, 0),
                2,
            )
            cv2.putText(
                frame,
                angles_txt,
                (12, 52),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.52,
                (255, 255, 0),
                1,
            )
            _draw_serial_hud(frame, cfg, serial_link, dry_run=dry_run, stopped=stopped)
            if session:
                if (action == "resume" and stopped and raw is not None and not recovered
                        and not session.halt.is_set() and not session.quit.is_set()):
                    stopped = _toggle_stop(serial_link, stopped, dry_run=dry_run)
                state = "Podgląd" if not serial_link else (
                    "USB" if serial_link.connected else "Rozłączono")
                if serial_link and serial_link.pwm_fault:
                    state = "Awaria PWM"
                session.latest = (frame, last_proc.angles if last_proc else cfg.rest_angles,
                                  serial_link.last_status if serial_link else None,
                                  state, stopped, status, fps)
                key = ord(action) if action in ("r", "f", "i", "1", "2") else -1
            else:
                cv2.putText(
                    frame,
                    "s/Spacja: STOP/WZNOW | i: IK | h: dom | p: status | r: nagraj | f: precyzja | q: wyjscie",
                    (12, frame.shape[0] - 14),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.42,
                    (180, 180, 180),
                    1,
                )

                cv2.imshow("podglad", frame)
                if viz_3d:
                    from host.scene import render
                    cv2.imshow("ramie 3D", render(last_proc.angles if last_proc is not None else cfg.rest_angles, cfg))
                if viz_2d:
                    viz_angles = last_proc.angles if last_proc is not None else cfg.rest_angles
                    viz_ik = last_proc.ik if last_proc is not None else None
                    viz_grip = last_proc.grip_mm if last_proc is not None else cfg.gripper.w_center
                    arm_img = render_arm_2d_view(viz_angles, cfg, ik=viz_ik, grip_mm=viz_grip)
                    cv2.imshow("ramie 2D", arm_img)
                key = cv2.waitKey(1) & 0xFF
            if key == ord("f"):
                control.toggle()
            elif calibrate and raw is not None and key == ord("1"):
                corner = raw[0, :2].copy()
                if session:
                    session.notice = ""
            elif calibrate and corner is not None and raw is not None and key == ord("2"):
                try:
                    save_profile(calibrate, [corner, raw[0, :2]])
                except ValueError as exc:
                    print(exc)
                    if session:
                        session.notice = "Zbyt mały zakres. Powtórz kroki 1 i 2."
                else:
                    if session:
                        session.saved = True
                    print(f"Zapisano profil {calibrate}")
                    break
            elif key == ord("r"):
                recording = not recording
                if recording:
                    recorded_frames.clear()
                    times.clear()
                    missing = False
                    gaps.clear()
                    recording_start = time.monotonic()
                    print("[REC] Start nagrywania (wciśnij 'r', aby zatrzymać i zapisać).")
                else:
                    save_recorded_landmarks(recorded_frames, save_path, overwrite=False, times=times, gaps=gaps)
            elif key == ord("i"):
                processor.set_ik(not processor.use_ik)
                print(f"[TRYB] Przełączono na {'IK (Etap 2)' if processor.use_ik else 'bezpośredni (Etap 1)'}.")
            elif key in (ord("s"), ord(" ")):
                stopped = _toggle_stop(serial_link, stopped, dry_run=dry_run)
            elif key == ord("h"):
                _send_simple(serial_link, "<H>", dry_run=dry_run)
            elif key == ord("p"):
                _send_simple(serial_link, "<P>", dry_run=dry_run)
            elif key in (ord("q"), 27):
                break
    finally:
        cap.release()
        if not session:
            cv2.destroyAllWindows()
        landmarker.close()
        if recording:
            save_recorded_landmarks(recorded_frames, save_path, overwrite=False, times=times, gaps=gaps)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sterowanie ramieniem robota gestami dłoni (kamera lub replay .npy/.npz)."
    )
    parser.add_argument(
        "--config",
        default=str(DEFAULT_CONFIG_PATH),
        help="Ścieżka do pliku konfiguracyjnego YAML (domyślnie host/config.yaml)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Tylko wypisuj ramki (bez serialu)")
    parser.add_argument("--no-filter", action="store_true", help="Wyłącz filtr EMA i martwą strefę")
    parser.add_argument(
        "--ik",
        action="store_true",
        help="Użyj kinematyki odwrotnej 2D (Etap 2) dla barku, łokcia i nadgarstka",
    )
    parser.add_argument(
        "--no-level",
        action="store_true",
        help="W trybie --ik wyłącz automatyczne poziomowanie chwytaka (pochylenie z dłoni)",
    )
    parser.add_argument("--viz-3d", action="store_true", help="Podgląd 3D zadanych kątów")
    parser.add_argument(
        "--viz-2d",
        action="store_true",
        help="Pokaż dodatkowe okno z bocznym podglądem 2D ramienia",
    )
    parser.add_argument(
        "--port",
        default=None,
        help="Port szeregowy Arduino (np. COM3, /dev/ttyUSB0 lub 'auto')",
    )
    parser.add_argument(
        "--baudrate",
        type=int,
        default=None,
        help="Prędkość portu szeregowego (domyślnie 115200 z config.yaml)",
    )
    parser.add_argument(
        "--ready-timeout",
        type=float,
        default=5.0,
        help="Limit czasu [s] oczekiwania na READY po otwarciu portu",
    )
    parser.add_argument(
        "--status-hz",
        type=float,
        default=4.0,
        help="Częstotliwość odpytywania <P> (pozycja + FSR) w Hz; 0 = tylko ręcznie klawiszem 'p'",
    )
    parser.add_argument("--model", default=None, help="Nadpisz ścieżkę do modelu MediaPipe .task")
    parser.add_argument("--cam", type=int, default=None, help="Nadpisz indeks kamery")
    parser.add_argument(
        "--out",
        default="tests/recorded_hand.npz",
        help="Ścieżka zapisu nagranych punktów dłoni (.npz lub .npy)",
    )
    parser.add_argument(
        "--replay",
        default=None,
        help="Odtwórz nagrany plik .npy/.npz zamiast używać kamery",
    )
    parser.add_argument(
        "--replay-fps",
        type=float,
        default=None,
        help="Wymuś stałe FPS zamiast czasu nagrania lub ustawień kamery",
    )
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Zapętl odtwarzanie w trybie GUI --replay",
    )
    parser.add_argument(
        "--no-gui",
        action="store_true",
        help="Tryb bez okna OpenCV (tylko w połączeniu z --replay)",
    )
    parser.add_argument(
        "--realtime",
        action="store_true",
        help="Zachowaj odstępy czasowe między klatkami w trybie --replay --no-gui",
    )
    parser.add_argument("--log", type=Path, help="Plik dziennika zdarzeń")
    parser.add_argument("--hand", choices=("auto", "left", "right"), default="auto", help="Strona operatora")
    parser.add_argument("--sensitivity", type=float, default=1.0, help="Czułość XY od 0.1 do 2")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--profile", type=Path, help="Profil zakresu ruchu XY w JSON")
    group.add_argument("--calibrate", type=Path, help="Nowy profil JSON, tylko z --dry-run")
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    """Punkt wejścia CLI: błędy konfiguracji, kamery, modelu i portu kończą się czytelnym komunikatem."""
    try:
        _main(argv)
    except KeyboardInterrupt:
        print("\n[INFO] Przerwano (Ctrl+C).")
    except (FileNotFoundError, RuntimeError, TimeoutError, ValueError, OSError) as exc:
        print(f"[BŁĄD] {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


def _main(argv: Sequence[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not 0.1 <= args.sensitivity <= 2:
        parser.error("Czułość poza zakresem 0.1–2.")
    if args.replay and (args.profile or args.calibrate or args.hand != "auto" or args.sensitivity != 1):
        parser.error("Opcje śledzenia wymagają kamery.")
    if args.calibrate and (not args.dry_run or args.calibrate.suffix != ".json" or args.calibrate.exists()):
        parser.error("Kalibracja wymaga --dry-run oraz nowej ścieżki .json.")
    profile = load_profile(args.profile) if args.profile else None
    if args.replay_fps is not None:
        _fps(args.replay_fps)
    if not math.isfinite(args.ready_timeout) or args.ready_timeout <= 0:
        parser.error("Niepoprawny czas oczekiwania na READY.")
    if not math.isfinite(args.status_hz) or args.status_hz < 0:
        parser.error("Niepoprawna częstotliwość statusu.")
    if args.log:
        if args.log.suffix != ".log":
            parser.error("Dziennik wymaga rozszerzenia .log.")
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                            handlers=[RotatingFileHandler(args.log, maxBytes=1000000, backupCount=2, encoding="utf-8")])
        logging.info("Start programu, dry_run=%s", args.dry_run)
    cfg = load_config(args.config)
    use_filter = not args.no_filter

    if args.replay is None and args.no_gui:
        parser.error("Flaga --no-gui wymaga podania --replay.")

    link: SerialLink | None = None
    if args.replay is None and Path(args.out).suffix not in (".npz", ".npy"):
        parser.error("Nagranie wymaga rozszerzenia .npz lub .npy.")
    if args.no_gui and args.loop:
        parser.error("--loop wymaga okna replay.")
    recording_data = _recording(args.replay) if args.replay is not None else None
    if not args.dry_run:
        if args.replay is None:
            resolve_model_path(args.model or cfg.mediapipe.model_path)
        link = SerialLink.from_config(
            cfg,
            port=args.port,
            baudrate=args.baudrate,
            ready_timeout=args.ready_timeout,
        )
        print("[SERIAL] Łączenie z Maker Uno i oczekiwanie na READY...")
        link.connect(wait_for_ready=True)
        logging.info("Połączono z %s", link.port_name)
        print(f"[SERIAL] Połączono z {link.port_name} @ {link.baudrate} (READY).")

    keep_level = False if args.no_level else None

    try:
        if args.replay is not None:
            run_replay(
                args.replay,
                cfg,
                dry_run=args.dry_run,
                use_filter=use_filter,
                use_ik=args.ik,
                keep_level=keep_level,
                viz_2d=args.viz_2d,
                viz_3d=args.viz_3d,
                recording_data=recording_data,
                fps=args.replay_fps,
                loop=args.loop,
                no_gui=args.no_gui,
                realtime=args.realtime,
                serial_link=link,
                status_hz=args.status_hz,
            )
        else:
            run_live(
                cfg,
                dry_run=args.dry_run,
                model_path=args.model,
                cam_index=args.cam,
                profile=profile,
                calibrate=args.calibrate,
                hand=args.hand,
                sensitivity=args.sensitivity,
                out_path=args.out,
                use_filter=use_filter,
                use_ik=args.ik,
                keep_level=keep_level,
                viz_2d=args.viz_2d,
                viz_3d=args.viz_3d,
                serial_link=link,
                status_hz=args.status_hz,
            )
    finally:
        if link is not None:
            link.close(go_home=sys.exc_info()[0] is None)


if __name__ == "__main__":
    main()

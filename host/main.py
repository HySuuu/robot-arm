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

from host.config import DEFAULT_CONFIG_PATH, AppConfig, load_config
from host.filters import AngleFilter
from host.ik import IKResult, map_hand_to_angles_ik, render_arm_2d_view
from host.mapping import GripperCmd, RollTracker, map_hand_to_angles
from host.serial_link import SerialLink

HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
)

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


def _unique_path(path: Path) -> Path:
    """Zwraca ``path`` albo – jeśli plik istnieje – wariant z datą i godziną w nazwie."""
    if not path.exists():
        return path
    stamp = time.strftime("%Y%m%d_%H%M%S")
    candidate = path.with_name(f"{path.stem}_{stamp}{path.suffix}")
    n = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}_{stamp}_{n}{path.suffix}")
        n += 1
    return candidate


def save_recorded_landmarks(
    frames: list[np.ndarray],
    out_path: Path,
    *,
    overwrite: bool = True,
    times: list[float] | None = None,
    gaps: list[bool] | None = None,
) -> Path | None:
    """Zapisuje klatki do .npy/.npz. Przy ``overwrite=False`` nie nadpisuje istniejącego pliku."""
    if not frames:
        print("[REC] Brak nagranych klatek z dłonią — nic nie zapisano.")
        return None
    out_path = Path(out_path)
    if not overwrite:
        out_path = _unique_path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.stack(frames, axis=0).astype(np.float32)
    if out_path.suffix == ".npz":
        stamps = np.asarray(times, dtype=float)
        _check_times(stamps, len(arr))
        missing = np.zeros(len(arr), dtype=bool) if gaps is None else np.asarray(gaps, dtype=bool)
        if missing.shape != (len(arr),):
            raise ValueError("Niepoprawna liczba oznaczeń przerw.")
        np.savez(out_path, frames=arr, times=stamps, gaps=missing)
    else:
        np.save(out_path, arr)
    print(f"[REC] Zapisano {arr.shape[0]} klatek do {out_path} (kształt {arr.shape}).")
    return out_path


def load_recorded_landmarks(path: str | Path) -> np.ndarray:
    """Wczytuje nagrane punkty dłoni z pliku .npy/.npz o kształcie ``(N, 21, 3)``."""
    in_path = Path(path)
    return _recording(in_path)[0]


def _check_times(stamps, count):
    if (stamps.shape != (count,) or not np.isfinite(stamps).all()
            or stamps[0] < 0 or np.any(np.diff(stamps) < 0)):
        raise ValueError("Niepoprawne czasy nagrania.")


def _recording(in_path):
    data = np.load(in_path, allow_pickle=False)
    stamps = None
    gaps = None
    if isinstance(data, np.lib.npyio.NpzFile):
        with data:
            if not {"frames", "times"}.issubset(data.files):
                raise ValueError("Brak frames lub times w nagraniu.")
            arr = data["frames"]
            stamps = data["times"].astype(float)
            if "gaps" in data:
                gaps = data["gaps"].astype(bool)
    else:
        arr = data
    if arr.ndim != 3 or arr.shape[1:] != (21, 3) or arr.shape[0] == 0:
        raise ValueError(
            f"Nieprawidłowy kształt pliku {in_path}: {arr.shape} (oczekiwano (N, 21, 3), N > 0)."
        )
    if stamps is not None:
        _check_times(stamps, len(arr))
    arr = arr.astype(np.float32, copy=False)
    if not np.isfinite(arr).all():
        raise ValueError("Nieprawidłowe punkty dłoni.")
    if gaps is not None and gaps.shape != (len(arr),):
        raise ValueError("Niepoprawna liczba oznaczeń przerw.")
    return arr, stamps, gaps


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


def _draw_active_zone(frame: np.ndarray, cfg: AppConfig) -> None:
    import cv2

    h, w = frame.shape[:2]
    x0, x1 = sorted(cfg.mapping.base_x.src)
    y0, y1 = sorted(cfg.mapping.shoulder_y.src)
    pt1 = (int(x0 * w), int(y0 * h))
    pt2 = (int(x1 * w), int(y1 * h))
    cv2.rectangle(frame, pt1, pt2, (70, 70, 70), 1)


def _draw_landmarks(frame: np.ndarray, lm: np.ndarray) -> None:
    import cv2

    h, w = frame.shape[:2]
    pts = [(int(float(x) * w), int(float(y) * h)) for x, y, _ in lm]
    for i, j in HAND_CONNECTIONS:
        cv2.line(frame, pts[i], pts[j], (180, 180, 180), 1)
    for px, py in pts:
        cv2.circle(frame, (px, py), 3, (0, 0, 255), -1)


def _draw_serial_hud(
    frame: np.ndarray,
    cfg: AppConfig,
    serial_link: SerialLink | None,
    *,
    dry_run: bool,
    stopped: bool,
) -> None:
    import cv2

    if serial_link is None:
        conn_txt = "SERIAL: DRY-RUN" if dry_run else "SERIAL: BRAK"
        conn_col = (200, 200, 200)
    elif serial_link.connected:
        conn_txt = f"SERIAL: {serial_link.port_name} [OK]"
        conn_col = (0, 230, 120)
    else:
        conn_txt = f"SERIAL: {serial_link.port_name or '-'} [ROZLACZONO]"
        conn_col = (0, 80, 255)

    if stopped:
        conn_txt += " | [STOP]"
        conn_col = (0, 0, 255)

    cv2.putText(
        frame,
        conn_txt,
        (12, 76),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.50,
        conn_col,
        1,
    )

    if serial_link is not None and serial_link.last_status is not None:
        st = serial_link.last_status
        pos_str = ",".join(str(a) for a in st.angles)
        fsr_val = st.fsr if st.fsr is not None else 0
        thr = max(1, cfg.firmware.fsr_threshold)
        age = max(0, time.monotonic() - st.timestamp)
        fsr_txt = f"UNO POS: <{pos_str}> | FSR: {fsr_val}/{cfg.firmware.fsr_threshold} | {age:.1f}s | ERR {serial_link.error_count}"
        cv2.putText(
            frame,
            fsr_txt,
            (12, 98),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.46,
            (220, 220, 255),
            1,
        )

        # Wizualny pasek nacisku FSR (skala do 1.5 * próg lub min 400)
        bar_x, bar_y, bar_w, bar_h = 12, 106, 180, 10
        bar_max = max(400, int(thr * 1.5))
        fill_w = int(min(1.0, fsr_val / float(bar_max)) * bar_w)
        if cfg.firmware.fsr_threshold > 0 and fsr_val >= cfg.firmware.fsr_threshold:
            bar_col = (0, 0, 255)
        elif cfg.firmware.fsr_threshold > 0 and fsr_val >= int(cfg.firmware.fsr_threshold * 0.7):
            bar_col = (0, 165, 255)
        else:
            bar_col = (0, 220, 0)
        cv2.rectangle(frame, (bar_x, bar_y), (bar_x + bar_w, bar_y + bar_h), (120, 120, 120), 1)
        if fill_w > 0:
            cv2.rectangle(frame, (bar_x + 1, bar_y + 1), (bar_x + fill_w, bar_y + bar_h - 1), bar_col, -1)
        if cfg.firmware.fsr_threshold > 0:
            thr_x = bar_x + int(min(1.0, cfg.firmware.fsr_threshold / float(bar_max)) * bar_w)
            cv2.line(frame, (thr_x, bar_y - 2), (thr_x, bar_y + bar_h + 2), (255, 255, 255), 1)

    if serial_link is not None and serial_link.last_error:
        cv2.putText(
            frame,
            f"ERR: {serial_link.last_error[:60]}",
            (12, 134),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.46,
            (0, 80, 255),
            1,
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
    fps: float | None = None,
    loop: bool = False,
    no_gui: bool = False,
    realtime: bool = False,
    serial_link: SerialLink | None = None,
    status_hz: float = 4.0,
) -> list[ProcessResult]:
    """Odtwarza nagrane punkty dłoni z pliku .npy/.npz przez ten sam potok mapowania i filtrów."""
    frames, stamps, gaps = _recording(replay_path)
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
                time.sleep(max(0.0, deadline - time.monotonic()))
            _maintain_serial(serial_link)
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

        _poll_serial_events(serial_link)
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
                or (not paused and now >= next_frame_time)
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
                if step_once or idx == 0:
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

            if redraw or (serial_link is not None and (paused or finished)):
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
                stopped = not stopped
                redraw = True
            elif key == ord("h"):
                _send_simple(serial_link, "<H>", dry_run=dry_run)
            elif key == ord("p"):
                _send_simple(serial_link, "<P>", dry_run=dry_run)
            # Krok na pauzie zmienia tylko podgląd. Ręczny STOP ma pierwszeństwo.
            if serial_link is not None:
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


def _open_camera(cv2, eff_cam, cfg):
    cap = cv2.VideoCapture(eff_cam)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.camera.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.camera.height)
    cap.set(cv2.CAP_PROP_FPS, cfg.camera.fps)

    return cap


def _read_camera(cap, cv2, eff_cam, cfg, serial_link):
    recovered = False
    ok, frame = cap.read()
    if not ok:
        logging.warning("Brak obrazu, ponawiam odczyt.")
        ok, frame = cap.read()
    if not ok:
        recovered = True
        if serial_link is not None:
            serial_link.send_stop()
        logging.error("Utrata kamery, zażądano STOP.")
        print("[KAMERA] Utrata obrazu. STOP. Po odzyskaniu obrazu wznów klawiszem S.")
        cap.release()
        cap = _open_camera(cv2, eff_cam, cfg)
        ok, frame = cap.read()
        if not ok:
            cap.release()
            raise RuntimeError("Nie odzyskano obrazu. Sprawdź kamerę i uruchom program ponownie.")

    return cap, frame, recovered


def run_live(
    cfg: AppConfig,
    *,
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
        num_hands=1,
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

    try:
        while True:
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

            _draw_active_zone(frame, cfg)
            status = "BRAK DLONI"
            angles_txt = "-"

            if bool(res.hand_landmarks) != visible:
                visible = bool(res.hand_landmarks)
                logging.info("Dłoń widoczna: %s", visible)
            if res.hand_landmarks:
                if (
                    last_hand_seen is not None
                    and (now_mono - last_hand_seen) >= cfg.filter.reset_after_lost_s
                ):
                    processor.reset_tracking()
                last_hand_seen = now_mono

                lm = np.array(
                    [[p.x, p.y, p.z] for p in res.hand_landmarks[0]],
                    dtype=np.float32,
                )
                if recording:
                    recorded_frames.append(lm.copy())
                    times.append(now_mono - recording_start)
                    gaps.append(missing)
                    missing = False

                _draw_landmarks(frame, lm)

                proc = processor.process(lm)
                last_proc = proc
                angles_txt = f"{proc.packet} | grip={proc.grip_mm:.1f}mm | s={proc.scale:.2f}"
                status = "DLON WYKRYTA"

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
            cv2.putText(
                frame,
                "s/Spacja: STOP/WZNOW | i: IK | h: dom | p: status | r: nagraj | q/Esc: wyjscie",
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
            if key == ord("r"):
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
    if not args.dry_run:
        if args.replay is not None:
            _recording(args.replay)
        else:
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

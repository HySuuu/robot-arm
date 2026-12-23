"""Odtwarzanie nagrań z podglądem lub bez okna."""

from __future__ import annotations

import logging
import math
from pathlib import Path
import time

import numpy as np

from host.config import AppConfig
from host.ik import render_arm_2d_view
from host.motion.processing import LandmarkProcessor, ProcessResult
from host.runtime.recording import read_recording
from host.serial_link import SerialLink
from host.serial_link.serial_control import _maintain_serial, _poll_serial_events, _send_simple
from host.vision.hud import _draw_active_zone, _draw_landmarks, _draw_serial_hud


def validate_fps(value: float) -> float:
    if not math.isfinite(value) or value <= 0 or not math.isfinite(1.0 / value):
        raise ValueError("FPS musi być dodatnią, skończoną liczbą.")
    return value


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
    frames, stamps, gaps = read_recording(replay_path) if recording_data is None else recording_data
    processor = LandmarkProcessor(cfg, use_filter=use_filter, use_ik=use_ik, keep_level=keep_level)
    target_fps = float(fps if fps is not None else cfg.camera.fps)
    frame_dt = 1.0 / validate_fps(target_fps)
    min_dt = 1.0 / validate_fps(cfg.serial.send_hz) if serial_link is not None else 0.0

    def interval(i):
        if stamps is not None and fps is None and i:
            return float(stamps[i] - stamps[i - 1])
        return frame_dt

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

    def poll_status():
        nonlocal last_status_req
        now = time.monotonic()
        if (
            serial_link is not None
            and serial_link.connected
            and status_interval > 0
            and (now - last_status_req) >= status_interval
        ):
            last_status_req = now
            serial_link.request_status()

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
                        # Odpytywanie podtrzymuje łączność w przerwach nagrania.
                        poll_status()
                deadline = time.monotonic()
            if serial_link is not None:
                _check_headless(serial_link)
            res = processor.process_recorded(frames, stamps, gaps, i)
            results.append(res)
            if dry_run:
                print(res.packet)
            elif serial_link is not None and serial_link.connected and not serial_link.stopped:
                transmit(res.packet, interval(i), i == len(frames) - 1)
            if realtime and frame_dt > 0:
                poll_status()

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
            from host.simulation.scene import render

            cv2.imshow("ramie 3D", render(last_res.angles, cfg))
        if viz_2d:
            arm_img = render_arm_2d_view(last_res.angles, cfg, ik=last_res.ik, grip_mm=last_res.grip_mm)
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
                last_res is None or step_once or (not paused and not stopped and now >= next_frame_time)
            )
            if should_advance:
                last_lm = frames[idx]
                shown_idx = idx
                last_res = processor.process_recorded(frames, stamps, gaps, idx)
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
                if serial_link is not None and not serial_link.connected:
                    serial_link.send_resume()  # zgoda na ponowne połączenie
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

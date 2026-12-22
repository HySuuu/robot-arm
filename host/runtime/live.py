"""Sterowanie ramieniem z kamery i rejestracja ruchu."""

from __future__ import annotations

import logging
from pathlib import Path
import sys
import time

from host.config import AppConfig
from host.ik import render_arm_2d_view
from host.motion.mapping import fingers_up
from host.motion.processing import LandmarkProcessor, ProcessResult
from host.runtime.recording import RecordingBuffer
from host.serial_link import SerialLink
from host.serial_link.serial_control import _maintain_serial, _send_simple, _toggle_stop
from host.vision.camera import _open_camera, _read_camera
from host.vision.exhibit import Gate, classify, classify_open, pinch_preview
from host.vision.hud import _draw_landmarks, _draw_serial_hud
from host.vision.tracking import HandTracker, WristControl, save_profile

MODEL_DOWNLOAD_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/latest/hand_landmarker.task"
)
REPO_ROOT = Path(__file__).resolve().parents[2]


def resolve_model_path(model_path: str | Path) -> Path:
    """Znajduje plik modelu przy EXE, w katalogu roboczym lub w katalogu projektu."""
    candidate = Path(model_path)
    if getattr(sys, "frozen", False) and not candidate.is_absolute():
        installed = Path(sys.executable).parent / candidate
        if installed.is_file():
            return installed.resolve()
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

    extended = session is not None and getattr(session, "gestures", False) and serial_link is None and not calibrate
    opts = mp.tasks.vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=eff_model.read_bytes()),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_hands=2 if extended else 1,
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
    processor = LandmarkProcessor(cfg, use_filter=use_filter, use_ik=use_ik, keep_level=keep_level)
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
    recording: RecordingBuffer | None = None
    missing = False
    tracker = HandTracker(hand, cfg.camera.flip_horizontal, max(0.1, cfg.filter.reset_after_lost_s))
    control = WristControl(cfg, profile, sensitivity)
    gate = Gate()
    pinch = False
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
            event = ""
            if extended:
                label = classify(raw)
                if len(res.hand_landmarks) == 2:
                    label = "STOP" if all(
                        classify_open(hand) for hand in res.hand_landmarks
                    ) else ""
                event = gate.update(label, now_mono)
                if label:
                    status += " | " + label
                if label != "PINCETA" and (raw is None or label in ("STOP", "V", "KCIUK")):
                    pinch = False
                if event == "V":
                    control.toggle()
                elif event == "STOP":
                    stopped = True
                    session.stop()
                elif event == "PINCETA":
                    pinch = True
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
                if recording is not None:
                    recording.append(lm, now_mono, missing)
                    missing = False

                _draw_landmarks(frame, raw)

                proc = processor.process(lm)
                if pinch:
                    pinch = all(fingers_up(raw)[1:])
                    if pinch:
                        proc = pinch_preview(proc, raw, cfg)
                        status += " | CHWYT MM"
                if event == "KCIUK" and not stopped:
                    session.waypoints.put(list(map(float, proc.angles)))
                if not (extended and stopped):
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
            rec_txt = f" | REC ({len(recording.frames)})" if recording else ""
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
                if (
                    action == "resume"
                    and stopped
                    and raw is not None
                    and not recovered
                    and not session.halt.is_set()
                    and not session.quit.is_set()
                ):
                    stopped = _toggle_stop(serial_link, stopped, dry_run=dry_run)
                state = "Podgląd" if not serial_link else ("USB" if serial_link.connected else "Rozłączono")
                if serial_link and serial_link.pwm_fault:
                    state = "Awaria PWM"
                session.latest = (
                    frame,
                    last_proc.angles if last_proc else cfg.rest_angles,
                    serial_link.last_status if serial_link else None,
                    state,
                    stopped,
                    status,
                    fps,
                )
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
                    from host.simulation.scene import render

                    cv2.imshow(
                        "ramie 3D",
                        render(last_proc.angles if last_proc is not None else cfg.rest_angles, cfg),
                    )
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
                if recording is None:
                    recording = RecordingBuffer(Path(out_path), time.monotonic())
                    missing = False
                    print("[REC] Start nagrywania (wciśnij 'r', aby zatrzymać i zapisać).")
                else:
                    finished, recording = recording, None
                    finished.save()
            elif key == ord("i"):
                processor.set_ik(not processor.use_ik)
                print(
                    f"[TRYB] Przełączono na {'IK (Etap 2)' if processor.use_ik else 'bezpośredni (Etap 1)'}."
                )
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
        if recording is not None:
            recording.save()

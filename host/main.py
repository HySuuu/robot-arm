"""Główny program na laptopie: wizja MediaPipe, filtrowanie, nagrywanie i odtwarzanie .npy."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
import sys
import time

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from host.config import AppConfig, DEFAULT_CONFIG_PATH, load_config
from host.filters import AngleFilter
from host.mapping import GripperCmd, map_hand_to_angles

HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
)


@dataclass(frozen=True)
class ProcessResult:
    raw_angles: list[float]
    angles: list[float]
    grip_mm: float
    scale: float
    packet: str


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


def save_recorded_landmarks(frames: list[np.ndarray], out_path: Path) -> None:
    if not frames:
        print("[REC] Brak nagranych klatek z dłonią — nic nie zapisano.")
        return
    out_path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.stack(frames, axis=0).astype(np.float32)
    np.save(out_path, arr)
    print(f"[REC] Zapisano {arr.shape[0]} klatek do {out_path} (kształt {arr.shape}).")


def load_recorded_landmarks(path: str | Path) -> np.ndarray:
    """Wczytuje nagrane punkty dłoni z pliku ``.npy`` o kształcie ``(N, 21, 3)``."""
    in_path = Path(path)
    arr = np.load(in_path)
    if arr.ndim != 3 or arr.shape[1:] != (21, 3) or arr.shape[0] == 0:
        raise ValueError(
            f"Nieprawidłowy kształt pliku {in_path}: {arr.shape} (oczekiwano (N, 21, 3), N > 0)."
        )
    return arr.astype(np.float32, copy=False)


class LandmarkProcessor:
    """Wspólny potok przetwarzania dłoni dla kamery na żywo i odtwarzania ``.npy``."""

    def __init__(self, cfg: AppConfig, use_filter: bool = True) -> None:
        self.cfg = cfg
        self.use_filter = use_filter
        self.gripper = GripperCmd.from_config(cfg.gripper)
        self.angle_filter = AngleFilter.from_config(cfg) if use_filter else None

    def reset_filter(self) -> None:
        if self.angle_filter is not None:
            self.angle_filter.reset()

    def reset_all(self) -> None:
        self.reset_filter()
        self.gripper.reset()

    def process(self, lm: np.ndarray) -> ProcessResult:
        raw_angles, grip_mm, scale = map_hand_to_angles(lm, self.gripper, config=self.cfg)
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


def run_replay(
    replay_path: str | Path,
    cfg: AppConfig,
    *,
    dry_run: bool = False,
    use_filter: bool = True,
    fps: float | None = None,
    loop: bool = False,
    no_gui: bool = False,
    realtime: bool = False,
) -> list[ProcessResult]:
    """Odtwarza nagrane punkty dłoni z pliku ``.npy`` przez ten sam potok mapowania i filtrów."""
    frames = load_recorded_landmarks(replay_path)
    processor = LandmarkProcessor(cfg, use_filter=use_filter)
    target_fps = float(fps if fps is not None else cfg.camera.fps)
    frame_dt = (1.0 / target_fps) if target_fps > 0 else 0.0
    results: list[ProcessResult] = []

    if no_gui:
        for lm in frames:
            res = processor.process(lm)
            results.append(res)
            if dry_run:
                print(res.packet)
            if realtime and frame_dt > 0:
                time.sleep(frame_dt)
        return results

    import cv2

    idx = 0
    total = int(frames.shape[0])
    paused = False
    step_once = False
    last_frame_time = time.monotonic()
    last_res: ProcessResult | None = None

    try:
        while idx < total:
            now = time.monotonic()
            should_advance = (not paused and (now - last_frame_time) >= frame_dt) or step_once
            if last_res is None or should_advance:
                lm = frames[idx]
                last_res = processor.process(lm)
                results.append(last_res)
                if dry_run:
                    print(last_res.packet)
                last_frame_time = now
                step_once = False

                canvas = np.zeros((cfg.camera.height, cfg.camera.width, 3), dtype=np.uint8)
                _draw_active_zone(canvas, cfg)
                _draw_landmarks(canvas, lm)

                flt_tag = "FILTR:ON" if use_filter else "FILTR:OFF"
                pause_tag = " | PAUZA" if paused else ""
                cv2.putText(
                    canvas,
                    f"REPLAY {idx + 1}/{total} | {target_fps:.0f} FPS | {flt_tag}{pause_tag}",
                    (12, 26),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.58,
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
                cv2.putText(
                    canvas,
                    "Spacja: pauza | n: krok | r: restart | q/Esc: wyjscie",
                    (12, cfg.camera.height - 14),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.46,
                    (180, 180, 180),
                    1,
                )
                cv2.imshow("podglad (replay)", canvas)

                if not paused:
                    idx += 1
                    if idx >= total and loop:
                        idx = 0
                        processor.reset_all()

            key = cv2.waitKey(10) & 0xFF
            if key in (ord("q"), 27):
                break
            elif key == ord(" "):
                paused = not paused
            elif key == ord("n"):
                paused = True
                if idx < total - 1:
                    idx += 1
                elif loop:
                    idx = 0
                    processor.reset_all()
                step_once = True
            elif key == ord("r"):
                idx = 0
                processor.reset_all()
                last_res = None
    finally:
        cv2.destroyAllWindows()

    return results


def run_live(
    cfg: AppConfig,
    *,
    dry_run: bool = False,
    model_path: str | None = None,
    cam_index: int | None = None,
    out_path: str | Path = "tests/recorded_hand.npy",
    use_filter: bool = True,
) -> None:
    """Uruchamia podgląd z kamery na żywo z detekcją MediaPipe i nagrywaniem ``.npy``."""
    import cv2
    import mediapipe as mp

    eff_model = model_path if model_path is not None else cfg.mediapipe.model_path
    eff_cam = cam_index if cam_index is not None else cfg.camera.index

    opts = mp.tasks.vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=eff_model),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_hands=1,
        min_hand_detection_confidence=cfg.mediapipe.min_detection_confidence,
        min_hand_presence_confidence=cfg.mediapipe.min_presence_confidence,
        min_tracking_confidence=cfg.mediapipe.min_tracking_confidence,
    )
    landmarker = mp.tasks.vision.HandLandmarker.create_from_options(opts)

    cap = cv2.VideoCapture(eff_cam)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.camera.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.camera.height)
    cap.set(cv2.CAP_PROP_FPS, cfg.camera.fps)

    processor = LandmarkProcessor(cfg, use_filter=use_filter)
    send_interval = 1.0 / cfg.serial.send_hz

    t0 = time.monotonic()
    last_ts = -1
    last_send = 0.0
    last_hand_seen: float | None = None
    prev_loop = t0
    fps = 0.0

    recording = False
    recorded_frames: list[np.ndarray] = []
    save_path = Path(out_path)

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            if cfg.camera.flip_horizontal:
                frame = cv2.flip(frame, 1)

            now_mono = time.monotonic()
            dt = now_mono - prev_loop
            prev_loop = now_mono
            if dt > 0:
                inst_fps = 1.0 / dt
                fps = inst_fps if fps == 0.0 else (0.85 * fps + 0.15 * inst_fps)

            ts = max(int((now_mono - t0) * 1000), last_ts + 1)
            last_ts = ts

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            res = landmarker.detect_for_video(mp_img, ts)

            _draw_active_zone(frame, cfg)
            status = "BRAK DLONI"
            angles_txt = "-"

            if res.hand_landmarks:
                if (
                    last_hand_seen is not None
                    and (now_mono - last_hand_seen) >= cfg.filter.reset_after_lost_s
                ):
                    processor.reset_filter()
                last_hand_seen = now_mono

                lm = np.array(
                    [[p.x, p.y, p.z] for p in res.hand_landmarks[0]],
                    dtype=np.float32,
                )
                if recording:
                    recorded_frames.append(lm.copy())

                _draw_landmarks(frame, lm)

                proc = processor.process(lm)
                angles_txt = f"{proc.packet} | grip={proc.grip_mm:.1f}mm | s={proc.scale:.2f}"
                status = "DLON WYKRYTA"

                if (now_mono - last_send) >= send_interval:
                    last_send = now_mono
                    if dry_run:
                        print(proc.packet)

            rec_txt = f" | REC ({len(recorded_frames)})" if recording else ""
            flt_txt = "" if use_filter else " | NO-FILTER"
            cv2.putText(
                frame,
                f"FPS: {fps:.1f} | {status}{rec_txt}{flt_txt}",
                (12, 26),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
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

            cv2.imshow("podglad", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("r"):
                recording = not recording
                if recording:
                    recorded_frames.clear()
                    print("[REC] Start nagrywania (wciśnij 'r', aby zatrzymać i zapisać).")
                else:
                    save_recorded_landmarks(recorded_frames, save_path)
            elif key in (ord("q"), 27):
                break
    finally:
        if recording:
            save_recorded_landmarks(recorded_frames, save_path)
        cap.release()
        cv2.destroyAllWindows()
        landmarker.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sterowanie ramieniem robota gestami dłoni (kamera lub replay .npy)."
    )
    parser.add_argument(
        "--config",
        default=str(DEFAULT_CONFIG_PATH),
        help="Ścieżka do pliku konfiguracyjnego YAML (domyślnie host/config.yaml)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Tylko wypisuj ramki")
    parser.add_argument("--no-filter", action="store_true", help="Wyłącz filtr EMA i martwą strefę")
    parser.add_argument("--model", default=None, help="Nadpisz ścieżkę do modelu MediaPipe .task")
    parser.add_argument("--cam", type=int, default=None, help="Nadpisz indeks kamery")
    parser.add_argument(
        "--out",
        default="tests/recorded_hand.npy",
        help="Ścieżka zapisu nagranych punktów dłoni (.npy)",
    )
    parser.add_argument(
        "--replay",
        default=None,
        help="Odtwórz nagrany plik .npy zamiast używać kamery",
    )
    parser.add_argument(
        "--replay-fps",
        type=float,
        default=None,
        help="Docelowe FPS odtwarzania .npy (domyślnie z config.yaml)",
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
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    use_filter = not args.no_filter

    if args.replay is not None:
        run_replay(
            args.replay,
            cfg,
            dry_run=args.dry_run,
            use_filter=use_filter,
            fps=args.replay_fps,
            loop=args.loop,
            no_gui=args.no_gui,
            realtime=args.realtime,
        )
    else:
        if args.no_gui:
            parser.error("Flaga --no-gui wymaga podania --replay.")
        run_live(
            cfg,
            dry_run=args.dry_run,
            model_path=args.model,
            cam_index=args.cam,
            out_path=args.out,
            use_filter=use_filter,
        )


if __name__ == "__main__":
    main()

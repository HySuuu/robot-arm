"""Główny program na laptopie: wizja MediaPipe, filtrowanie, serial i odtwarzanie .npy/.npz."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import replace
import logging
from logging.handlers import RotatingFileHandler
import math
from pathlib import Path
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from host.build_info import read
from host.config import DEFAULT_CONFIG_PATH, AppConfig, load_config
from host.motion.processing import LandmarkProcessor as LandmarkProcessor
from host.motion.processing import ProcessResult as ProcessResult
from host.runtime.live import resolve_model_path as resolve_model_path
from host.runtime.live import run_live
from host.runtime.recording import load_recorded_landmarks as load_recorded_landmarks
from host.runtime.recording import read_recording
from host.runtime.recording import save_recorded_landmarks as save_recorded_landmarks
from host.runtime.replay import run_replay, validate_fps
from host.serial_link import SerialLink
from host.serial_link.journal import Journal
from host.serial_link.protocol import Feature
from host.serial_link.protocol import format_frame as format_frame
from host.vision.hand_latency import HandLatency
from host.vision.tracking import load_operator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sterowanie ramieniem robota gestami dłoni (kamera lub replay .npy/.npz)."
    )
    parser.add_argument(
        "--config",
        default=str(DEFAULT_CONFIG_PATH),
        help="Ścieżka do pliku konfiguracyjnego YAML (domyślnie host/config.yaml)",
    )
    parser.add_argument("--version", action="version", version=f"Robot Arm, commit {read().short}")
    parser.add_argument("--dry-run", action="store_true", help="Tylko wypisuj ramki (bez serialu)")
    parser.add_argument("--no-filter", action="store_true", help="Wyłącz wygładzanie i martwą strefę")
    parser.add_argument("--filter", choices=("ema", "one_euro", "kalman"), help="Wygładzanie kątów zamiast filter.kind")
    parser.add_argument(
        "--adaptive-deadband", action="store_true", help="Martwa strefa dopasowana do zmierzonego drżenia"
    )
    parser.add_argument("--latency", type=Path, help="Nowy plik CSV z opóźnieniem dłoń–model (tylko kamera)")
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
    parser.add_argument(
        "--arm",
        action="store_true",
        help="Uzbrój ramię od razu po połączeniu. Wymagane dla --replay --no-gui z portem; "
        "w oknie ruch uruchamia klawisz s",
    )
    parser.add_argument("--serial-log", type=Path, help="Dziennik ramek USB w JSONL (nowy lub dopisywany)")
    parser.add_argument("--log", type=Path, help="Plik dziennika zdarzeń")
    parser.add_argument(
        "--hand", choices=("auto", "left", "right"), default="auto", help="Dłoń operatora, przed dłonią z profilu"
    )
    parser.add_argument("--sensitivity", type=float, default=1.0, help="Czułość XY od 0.1 do 2")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--profile", type=Path, help="Profil operatora w JSON: zakres ruchu XY i dłoń")
    group.add_argument("--calibrate", type=Path, help="Nowy profil JSON, tylko z --dry-run")
    return parser


def wait_for_servos(link: SerialLink, cfg: AppConfig) -> None:
    """Czeka, aż sterownik włączy serwa po kolei, żeby początek nagrania nie przepadł."""
    if Feature.PULSES_ON_ARM not in link.firmware.features:
        return
    deadline = time.monotonic() + 6 * cfg.firmware.startup_delay_ms / 1000 + 0.1
    while time.monotonic() < deadline:
        if link.query_status() is None:
            raise RuntimeError("Brak odpowiedzi sterownika podczas włączania serw.")
        time.sleep(0.1)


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
    if args.no_filter and (args.filter or args.adaptive_deadband):
        parser.error("--no-filter wyklucza --filter i --adaptive-deadband.")
    if args.latency and (args.replay or args.latency.suffix != ".csv" or args.latency.exists()):
        parser.error("--latency wymaga kamery i nowej ścieżki .csv.")
    operator = load_operator(args.profile) if args.profile else None
    hand = operator.hand if operator and operator.hand and args.hand == "auto" else args.hand
    if args.replay_fps is not None:
        validate_fps(args.replay_fps)
    if not math.isfinite(args.ready_timeout) or args.ready_timeout <= 0:
        parser.error("Niepoprawny czas oczekiwania na READY.")
    if not math.isfinite(args.status_hz) or args.status_hz < 0:
        parser.error("Niepoprawna częstotliwość statusu.")
    if args.serial_log and (args.dry_run or args.serial_log.suffix != ".jsonl"):
        parser.error("--serial-log wymaga portu i rozszerzenia .jsonl.")
    if args.log:
        if args.log.suffix != ".log":
            parser.error("Dziennik wymaga rozszerzenia .log.")
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                            handlers=[RotatingFileHandler(args.log, maxBytes=1000000, backupCount=2, encoding="utf-8")])
        logging.info("Start programu, dry_run=%s", args.dry_run)
    cfg = load_config(args.config)
    options = cfg.filter
    if args.filter:
        options = replace(options, kind=args.filter)
    if args.adaptive_deadband:
        options = replace(options, adaptive_deadband=True)
    cfg = replace(cfg, filter=options)
    use_filter = not args.no_filter
    latency = HandLatency()

    if args.replay is None and args.no_gui:
        parser.error("Flaga --no-gui wymaga podania --replay.")

    link: SerialLink | None = None
    if args.replay is None and Path(args.out).suffix not in (".npz", ".npy"):
        parser.error("Nagranie wymaga rozszerzenia .npz lub .npy.")
    if args.no_gui and args.loop:
        parser.error("--loop wymaga okna replay.")
    if args.arm and (args.dry_run or not args.no_gui):
        parser.error("--arm dotyczy tylko --replay --no-gui z portem. W oknie użyj klawisza s.")
    if args.no_gui and not args.dry_run and not args.arm:
        parser.error("Ruch ramienia bez okna wymaga --arm. Zabezpiecz stanowisko albo użyj --dry-run.")
    recording_data = read_recording(args.replay) if args.replay is not None else None
    if not args.dry_run:
        if args.replay is None:
            resolve_model_path(args.model or cfg.mediapipe.model_path)
        link = SerialLink.from_config(
            cfg,
            port=args.port,
            baudrate=args.baudrate,
            ready_timeout=args.ready_timeout,
            journal=Journal(args.serial_log) if args.serial_log else None,
        )
        print("[SERIAL] Łączenie z Maker Uno i oczekiwanie na READY...")
        link.connect(wait_for_ready=True)
        logging.info("Połączono z %s", link.port_name)
        print(f"[SERIAL] Połączono z {link.port_name} @ {link.baudrate} (READY, STOP), {link.firmware}.")
        if not link.firmware.supported:
            print("[SERIAL] Firmware jest nowszy niż program. Działa tylko odczyt i STOP.")

    keep_level = False if args.no_level else None

    try:
        if link is not None and args.arm and not link.send_resume():
            raise RuntimeError("Nie udało się uzbroić sterownika.")
        if link is not None and args.arm:
            wait_for_servos(link, cfg)
        if link is not None and not args.arm:
            print("[SERIAL] Ramię czeka na uzbrojenie. Zabezpiecz stanowisko i naciśnij s w oknie.")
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
                profile=operator.zone if operator else None,
                calibrate=args.calibrate,
                hand=hand,
                sensitivity=args.sensitivity,
                out_path=args.out,
                use_filter=use_filter,
                use_ik=args.ik,
                keep_level=keep_level,
                viz_2d=args.viz_2d,
                viz_3d=args.viz_3d,
                serial_link=link,
                status_hz=args.status_hz,
                latency=latency,
            )
    finally:
        if latency.rows:
            print(f"[POMIAR] {latency}")
            if args.latency:
                latency.save(args.latency)
        if link is not None:
            link.close(go_home=sys.exc_info()[0] is None)
            if link.journal is not None:
                link.journal.close()


if __name__ == "__main__":
    main()

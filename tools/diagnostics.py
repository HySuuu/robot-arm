"""Diagnostyka stanowiska. Urządzenia są otwierane tylko na wyraźne żądanie."""

import argparse
import time

from host.config import load_config
from host.runtime.live import resolve_model_path
from host.serial_link import SerialLink
from tools.sync_config import sync_config


def check_vision(cfg, camera):
    import cv2
    import mediapipe as mp
    import numpy as np

    path = resolve_model_path(cfg.mediapipe.model_path)
    image = np.zeros((240, 320, 3), dtype=np.uint8)
    if camera:
        cap = cv2.VideoCapture(cfg.camera.index)
        try:
            ok, image = cap.read()
            if not ok:
                raise RuntimeError("Brak obrazu z kamery.")
            image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        finally:
            cap.release()
    options = mp.tasks.vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=path.read_bytes()),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
    )
    with mp.tasks.vision.HandLandmarker.create_from_options(options) as model:
        result = model.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=image), 0)
        print(
            "Model OK. Źródło:",
            "kamera" if camera else "obraz testowy",
            "Liczba dłoni:",
            len(result.hand_landmarks),
        )


def read_fsr(link, samples):
    link.connect()
    try:
        print("READY,", link.firmware)
        for i in range(samples):
            if i:
                time.sleep(0.2)
            status = link.query_status()
            if status is None or status.fsr is None:
                raise RuntimeError("Brak POS z odczytem FSR.")
            print("Kąty zadane przez Uno", status.commanded, "FSR", status.fsr)
    finally:
        link.close(go_home=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="store_true")
    parser.add_argument("--camera", action="store_true")
    parser.add_argument("--port", help="Port Arduino. Otwarcie może zresetować płytkę i poruszyć serwa.")
    parser.add_argument("--samples", type=int, default=1)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("Liczba próbek musi być dodatnia.")
    cfg = load_config()
    if not sync_config(check_only=True):
        raise SystemExit("Niezgodność config.h i config.yaml.")
    print("Konfiguracja OK. Próg FSR", cfg.firmware.fsr_threshold)
    if args.model or args.camera:
        check_vision(cfg, args.camera)
    if args.port:
        read_fsr(SerialLink.from_config(cfg, port=args.port), args.samples)


if __name__ == "__main__":
    main()

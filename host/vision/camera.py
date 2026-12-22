"""Otwieranie kamery i odzyskiwanie obrazu."""
import logging
import sys


def _open_camera(cv2, eff_cam, cfg):
    cap = None
    if sys.platform == "win32" and hasattr(cv2, "CAP_DSHOW"):
        try:
            cap = cv2.VideoCapture(eff_cam, cv2.CAP_DSHOW)
        except TypeError:
            cap = None
        if cap is not None and not cap.isOpened():
            cap.release()
            cap = None
    if cap is None:
        cap = cv2.VideoCapture(eff_cam)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.camera.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.camera.height)
    cap.set(cv2.CAP_PROP_FPS, cfg.camera.fps)
    if hasattr(cv2, "CAP_PROP_BUFFERSIZE"):
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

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

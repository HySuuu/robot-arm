"""Otwieranie kamery, jej rzeczywisty tryb i odzyskiwanie obrazu."""
from dataclasses import dataclass
import logging
import math
import sys

import numpy as np

FROZEN_S = 1.0


@dataclass(frozen=True)
class Mode:
    """Tryb podany przez sterownik po otwarciu. Zero lub pusty tekst oznacza brak danych."""

    width: int
    height: int
    fps: float
    fourcc: str
    backend: str
    buffer: int | None  # None, gdy sterownik nie obsługuje ustawienia
    rejected: tuple = ()  # ustawienia, których sterownik nie przyjął

    def __str__(self):
        parts = [f"{self.width}×{self.height}", f"{self.fps:g} FPS" if self.fps else "FPS nieznane"]
        parts += [p for p in (self.fourcc, self.backend) if p]
        if self.rejected:
            parts.append("odrzucone: " + ", ".join(self.rejected))
        return " • ".join(parts)


def _number(cap, prop):
    try:
        value = float(cap.get(prop))
    except Exception:  # noqa: BLE001 - sterownik może nie znać właściwości
        return 0.0
    return value if math.isfinite(value) and value > 0 else 0.0


def camera_mode(cv2, cap, cfg):
    """Porównuje ustawienia z odczytem, bo set() potrafi zwrócić True bez zmiany trybu."""
    code = int(_number(cap, cv2.CAP_PROP_FOURCC))
    raw = "".join(chr((code >> 8 * i) & 0xFF) for i in range(4))
    try:
        backend = cap.getBackendName()
    except Exception:  # noqa: BLE001 - brak nazwy nie przerywa pracy
        backend = ""
    width, height = (int(_number(cap, p)) for p in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT))
    fps = _number(cap, cv2.CAP_PROP_FPS)
    buffer = int(_number(cap, cv2.CAP_PROP_BUFFERSIZE)) or None
    wanted = cfg.camera
    rejected = []
    if (width, height) != (wanted.width, wanted.height):
        rejected.append("rozdzielczość")
    if fps and abs(fps - wanted.fps) > 1:
        rejected.append("FPS")
    if buffer != 1:
        rejected.append("bufor 1 klatki")
    return Mode(width, height, fps, raw if raw.isprintable() and raw.strip() else "", backend, buffer, tuple(rejected))


class FrozenWatch:
    """Wykrywa sterownik powtarzający tę samą klatkę. Obraz z matrycy zawsze ma szum."""

    def __init__(self):
        self.last = None
        self.since = None

    def update(self, frame, now):
        """True, gdy klatka różni się od poprzedniej."""
        if self.last is not None and np.array_equal(self.last, frame):
            return False
        self.last = frame.copy()
        self.since = now
        return True

    def frozen(self, now):
        return self.since is not None and now - self.since >= FROZEN_S


def _set(cap, prop, value):
    try:
        return bool(cap.set(prop, value))
    except Exception as exc:  # noqa: BLE001 - ustawienie jest opcjonalne
        logging.warning("Kamera odrzuciła ustawienie %s: %s", prop, exc)
        return False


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
    _configure(cv2, cap, cfg)
    return cap


def _configure(cv2, cap, cfg):
    _set(cap, cv2.CAP_PROP_FRAME_WIDTH, cfg.camera.width)
    _set(cap, cv2.CAP_PROP_FRAME_HEIGHT, cfg.camera.height)
    _set(cap, cv2.CAP_PROP_FPS, cfg.camera.fps)
    if hasattr(cv2, "CAP_PROP_BUFFERSIZE"):
        _set(cap, cv2.CAP_PROP_BUFFERSIZE, 1)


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

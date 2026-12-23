"""Źródło klatek dla wizji. Nie zależy od Qt, więc test może podstawić atrapę."""

from threading import Event, Thread
from time import monotonic, perf_counter_ns
from typing import Protocol

import cv2

from host.vision.camera import FrozenWatch, _open_camera, camera_mode

from .codes import Code
from .faults import message

RECOVER_S = 15  # tyle trwa ponawianie po utracie obrazu
RETRY_S = 0.5
STOP_S = 2.0  # sterownik po uśpieniu może nie wrócić z read()


class FrameSource(Protocol):
    latest: tuple | None  # (monotonic, klatka BGR) i opcjonalnie perf_counter_ns odczytu
    error: object  # pusty lub Message, po błędzie źródło jest zakończone
    mode: object  # host.vision.camera.Mode albo None
    frozen: bool
    session: int  # rośnie po ponownym otwarciu urządzenia

    def start(self) -> None: ...

    def stop(self) -> bool: ...


class OpenCVSource:
    """Czyta klatki w tle. Po przerwie, np. uśpieniu komputera, sam otwiera kamerę ponownie."""

    def __init__(self, index, cfg):
        self.index = index
        self.cfg = cfg
        self.latest = None
        self.error = ""
        self.mode = None
        self.frozen = False
        self.session = 0
        self._stop = Event()
        # Wątek daemon, bo zawieszonego sterownika nie da się bezpiecznie przerwać.
        self._thread = Thread(target=self.run, name=f"kamera-{index}", daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        """False, gdy sterownik nie oddał sterowania w wyznaczonym czasie."""
        self._stop.set()
        self._thread.join(STOP_S)
        return not self._thread.is_alive()

    def run(self):
        cap = None
        lost = None
        try:
            while not self._stop.is_set():
                if cap is None:
                    cap = _open_camera(cv2, self.index, self.cfg)
                    watch = FrozenWatch()
                    self.mode = None
                ok, img = cap.read()
                now, read_ns = monotonic(), perf_counter_ns()
                if not ok:
                    lost = lost or now
                    # Kamera, która nigdy nie dała obrazu, to zły numer, a nie przerwa.
                    if self.latest is None or now - lost > RECOVER_S:
                        self.error = message(Code.CAMERA_NO_PICTURE)
                        return
                    cap.release()
                    cap = None
                    self._stop.wait(RETRY_S)
                    continue
                if lost is not None:
                    lost = None
                    self.session += 1
                if self.mode is None and hasattr(cap, "get"):
                    self.mode = camera_mode(cv2, cap, self.cfg)
                # Powtórzona klatka nie odświeża czasu, więc po 1 s blokuje planowanie.
                if watch.update(img, now):
                    self.latest = (now, img, read_ns)
                self.frozen = watch.frozen(now)
        except Exception as exc:  # noqa: BLE001 - błąd sterownika pokazuje okno
            self.error = message(exc)
        finally:
            if cap is not None:
                cap.release()

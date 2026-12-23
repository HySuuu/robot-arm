"""Atrapy kamery i zadań wspólne dla testów okna wizji."""

from time import monotonic, sleep
from types import SimpleNamespace

from .jobs import Job


def still(image=None):
    """Kamera z klatką podaną przez test."""
    latest = None if image is None else (monotonic(), image)
    return SimpleNamespace(error="", latest=latest, mode=None, frozen=False, session=0, stop=lambda: True)


def finished(result=None, *, frame=0, session=0, evidence=None, error=None):
    """Zakończone zadanie z kolejki."""
    job = Job(None, frame=frame, session=session, evidence=evidence)
    job.result, job.error = result, error
    return job


class FakeCapture:
    """Kamera sterowana przez test. Kadr ma szum, chyba że obraz jest zamrożony."""

    def __init__(self, frame, fail_after=None, still=False):
        self.frame, self.fail_after, self.still = frame, fail_after, still
        self.count, self.released = 0, False

    def read(self):
        sleep(0.003)
        self.count += 1
        if self.fail_after is not None and self.count > self.fail_after:
            return False, None
        img = self.frame.copy()
        if not self.still:
            img[0, 0] = self.count % 256
        return True, img

    def release(self):
        self.released = True


def until(check, ms=3000):
    end = monotonic() + ms / 1000
    while not check():
        assert monotonic() < end, "Przekroczono czas testu"
        sleep(0.003)

"""Wątki obliczeń okien. Każde zadanie da się anulować i dokończyć przed zamknięciem programu."""

from time import monotonic
from weakref import WeakSet

from PySide6.QtCore import QThread, Signal
from shiboken6 import isValid


class Task(QThread):
    """Klasa bazowa. run() sprawdza isInterruptionRequested() jako token anulowania."""

    _all = WeakSet()

    def __init__(self):
        super().__init__()
        self._all.add(self)

    def shutdown(self):
        """Anuluje i czeka. Zniszczenie działającego QThread kończy cały program."""
        self.requestInterruption()
        self.wait()


def running():
    return [task for task in list(Task._all) if isValid(task) and task.isRunning()]


def stop_all():
    """Najpierw anuluje wszystkie, potem czeka, żeby czasy się nie sumowały."""
    tasks = running()
    for task in tasks:
        task.requestInterruption()
    for task in tasks:
        task.wait()


class Worker(Task):
    pickup = Signal(int, int)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.error = ""
        self.result = None
        self.deadline = None  # monotonic(), None bez limitu

    def expired(self):
        return self.deadline is not None and monotonic() >= self.deadline

    def run(self):
        try:
            self.result = self.fn(lambda: self.isInterruptionRequested() or self.expired())
        except InterruptedError as exc:
            self.error = "Przekroczono czas planowania • uprość scenę i ponów." if self.expired() else str(exc)
        except Exception as exc:  # noqa: BLE001 - handle errors in the Qt thread
            self.error = str(exc)

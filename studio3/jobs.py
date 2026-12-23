"""Kolejka obliczeń w jednym wątku. Wyniki odbiera wątek, który wywoła poll()."""

from queue import Empty, Queue
from threading import Event, Thread
from time import monotonic

from .codes import Code
from .faults import message


class Job:
    """fn(cancel, progress) zwraca wynik. Zapis pól po stronie wątku kończy się przed zdarzeniem done."""

    def __init__(self, fn, *, limit_s=None, **context):
        self.fn = fn
        self.limit_s = limit_s
        self.deadline = None
        self.error = None
        self.failure = None  # wyjątek, z którego powstał error
        self.result = None
        self.context = context
        self._cancel = Event()

    def cancel(self):
        self._cancel.set()

    def expired(self):
        return self.deadline is not None and monotonic() >= self.deadline

    def run(self, progress=lambda *_: None):
        self.deadline = None if self.limit_s is None else monotonic() + self.limit_s
        try:
            if self._cancel.is_set():
                raise InterruptedError
            self.result = self.fn(lambda: self._cancel.is_set() or self.expired(), progress)
        except InterruptedError:
            late = self.expired() and not self._cancel.is_set()
            self.error = message(Code.PLAN_TIME if late else Code.PLAN_CANCELLED)
        except Exception as exc:  # noqa: BLE001 - błąd pokazuje wątek odbiorcy
            self.error = message(exc)
            self.failure = exc


class JobQueue:
    def __init__(self, notify=lambda: None):
        self.notify = notify  # wywoływane z wątku obliczeń po każdym zdarzeniu
        self._inbox: Queue[Job | None] = Queue()
        self._events: Queue[tuple] = Queue()
        self._jobs: list[Job] = []
        self._thread: Thread | None = None

    def submit(self, job):
        if self._thread is None:
            self._thread = Thread(target=self._loop, name="obliczenia", daemon=True)
            self._thread.start()
        self._jobs.append(job)
        self._inbox.put(job)
        return job

    def _loop(self):
        while (job := self._inbox.get()) is not None:
            job.run(lambda *data, job=job: self._send("progress", job, data))
            self._send("done", job, ())

    def _send(self, *event):
        self._events.put(event)
        self.notify()

    def poll(self, timeout=0):
        """Zdarzenia (rodzaj, zadanie, dane) w kolejności. Bez timeout nie czeka."""
        found: list[tuple] = []
        try:
            while True:
                event = self._events.get(timeout=timeout) if timeout and not found else self._events.get_nowait()
                if event[0] == "done":
                    self._jobs.remove(event[1])
                found.append(event)
        except Empty:
            return found

    def close(self):
        """Anuluje wszystkie zadania i czeka na koniec wątku."""
        for job in self._jobs:
            job.cancel()
        if self._thread is not None:
            self._inbox.put(None)
            self._thread.join()
            self._thread = None
        self._events = Queue()
        self._jobs = []

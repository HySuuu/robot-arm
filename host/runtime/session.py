"""Pojedynczy wątek kamery i portu. Tk odbiera wyłącznie najnowszy obraz."""

from queue import Empty, SimpleQueue
from threading import Event, Thread

from host.runtime.live import resolve_model_path, run_live
from host.serial_link import SerialLink


class Session:
    def __init__(self):
        self.quit = Event()
        self.halt = Event()
        self.commands = SimpleQueue()
        self.latest = None
        self.latency = None
        self.gestures = False
        self.waypoints = SimpleQueue()
        self.error = None
        self.saved = False
        self.notice = ""
        self.thread = None

    def stop(self):
        self.halt.set()

    def command(self):
        if self.quit.is_set():
            return "quit"
        if self.halt.is_set():
            self.halt.clear()
            while not self.commands.empty():
                self.commands.get()
            return "stop"
        try:
            return self.commands.get_nowait()
        except Empty:
            return None

    def start(self, cfg, port, **kwargs):
        self.thread = Thread(target=self._worker, args=(cfg, port, kwargs))
        self.thread.start()

    def _worker(self, cfg, port, kwargs):
        link = None
        try:
            resolve_model_path(cfg.mediapipe.model_path)
            if port:
                link = SerialLink.from_config(cfg, port=port)
                link.connect()
                if not link.send_stop():
                    raise RuntimeError("Nie udało się wysłać STOP po READY.")
            if not self.quit.is_set():
                run_live(cfg, serial_link=link, dry_run=not port, session=self, **kwargs)
        except Exception as exc:  # noqa: BLE001 - przekaż błąd wątku do okna
            self.error = str(exc)
        finally:
            if link:
                if link.connected:
                    link.send_stop()
                link.close(go_home=False)

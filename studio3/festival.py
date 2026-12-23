"""Public offline playback. Isolated from the operator's project and USB."""

from bisect import bisect_right
from itertools import accumulate
from time import monotonic

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from host.config.tools import require
from host.simulation.assembly import draw_model

from .board import Board
from .screens import Dialog
from .tasks import Worker
from .vision import Held, automatic, identify, playback
from .watch import board_demo, locate, retry

MODES = (("color", "Kolory"), ("shape", "Kształty"), ("stack", "Wieża Jenga"))


def plan_show(cfg, mode, cancel):
    stacking = mode == "stack"
    frame = board_demo(stacking)
    items, _ = identify(frame, locate(frame), stacking, wide=True)
    batches, _ = retry(items, cfg, mode, cancel, automatic)
    frames = list(playback(batches))
    if not frames:
        raise ValueError("Brak klatek pokazu")
    return frames, list(accumulate(row[1] for row in frames))


class Festival(Dialog):
    setting = False

    def __init__(self, w):
        super().__init__(w)
        self.cfg = w.cfg
        self.setWindowTitle("Pokaz • symulacja offline")
        self.resize(980, 710)
        self.cache = {}
        self.worker = None
        self.mode = 0
        self.count = 0
        self.failures = set()
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.tick)
        self.delay = QTimer(self, singleShot=True)
        self.delay.timeout.connect(self.advance)
        layout = QVBoxLayout(self)
        self.title = QLabel("Wybierz zadanie dla ramienia")
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setStyleSheet("font-size:22px;font-weight:bold")
        layout.addWidget(self.title)
        self.screen = Board(self)
        self.screen.setText("Symulacja offline  •  wybierz 1, 2 lub 3")
        layout.addWidget(self.screen, 1)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.buttons = []
        for i, (_, name) in enumerate(MODES):
            b = QPushButton(f"{i + 1}   {name}")
            b.clicked.connect(lambda _, j=i: self.start(j))
            row.addWidget(b)
            self.buttons.append(b)
        self.loop = QCheckBox("Kolejne zadania")
        self.loop.setChecked(True)
        row.addWidget(self.loop)
        self.pause = QPushButton("Pauza")
        self.pause.setEnabled(False)
        self.pause.clicked.connect(self.toggle)
        row.addWidget(self.pause)
        for label, fn in [("Pełny ekran", self.full), ("Zakończ", self.reject)]:
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)

    def full(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def start(self, i, manual=True):
        if self.worker is not None:
            return
        if manual:
            self.failures.clear()
        self.delay.stop()
        self.timer.stop()
        self.pause.setEnabled(False)
        self.pause.setText("Pauza")
        self.mode = i
        if i in self.cache:
            self.begin()
            return
        self.title.setText(MODES[i][1] + " • obliczanie trasy…")
        self.screen.paint_frame(board_demo(i == 2))
        for b in self.buttons:
            b.setEnabled(False)
        self.worker = Worker(lambda cancel: plan_show(self.cfg, MODES[i][0], cancel))
        self.worker.finished.connect(self.ready)
        self.worker.start()

    def ready(self):
        job, self.worker = self.worker, None
        if job is None:
            return
        job.deleteLater()
        for b in self.buttons:
            b.setEnabled(True)
        if job.result is None:
            self.failed(job.error)
            return
        self.cache[self.mode] = job.result
        self.begin()

    def begin(self):
        self.pause.setEnabled(True)
        self.origin = monotonic()
        self.timer.start()
        self.tick()

    def toggle(self):
        if self.timer.isActive():
            self.elapsed = monotonic() - self.origin
            self.timer.stop()
            self.pause.setText("Wznów")
        else:
            self.origin = monotonic() - self.elapsed
            self.timer.start()
            self.pause.setText("Pauza")

    def tick(self):
        frames, times = self.cache[self.mode]
        at = min(len(frames) - 1, bisect_right(times, monotonic() - self.origin))
        q, _, scene, idx = frames[at]
        name = MODES[self.mode][1]
        try:
            img, _ = draw_model(
                q, self.cfg, -18, 42, 1.05, objects=scene[:-1], prop=Held(scene[-1]), wires=False
            )
            self.screen.paint_frame(img)
        except (ValueError, OSError, RuntimeError) as exc:
            self.failed(str(exc))
            return
        self.title.setText(
            f"{name}   •   element {idx} z {frames[-1][3]}   •   ukończone pokazy {self.count}"
        )
        if at == len(frames) - 1:
            self.timer.stop()
            self.pause.setEnabled(False)
            self.count += 1
            self.title.setText(f"{name}   •   gotowe!   •   ukończone pokazy {self.count}")
            self.delay.start(3000)

    def failed(self, error):
        self.timer.stop()
        self.pause.setEnabled(False)
        self.cache.pop(self.mode, None)
        self.failures.add(self.mode)
        self.title.setText("Pokaz wstrzymany • " + error)
        if len(self.failures) < len(MODES):
            self.delay.start(4000)

    def advance(self):
        if self.loop.isChecked():
            for offset in range(1, len(MODES) + 1):
                i = (self.mode + offset) % len(MODES)
                if i not in self.failures:
                    self.start(i, False)
                    return

    def keyPressEvent(self, event):
        if event.text() in ("1", "2", "3"):
            self.start(int(event.text()) - 1)
        elif event.key() == Qt.Key_F11:
            self.full()
        else:
            super().keyPressEvent(event)

    def done(self, code):
        self.timer.stop()
        self.delay.stop()
        if self.worker:
            self.worker.shutdown()
            self.worker = None
        super().done(code)


def launch_show(w):
    require(w.cfg.tool, "klocek")
    w.console.halt()
    dialog = Festival(w)
    dialog.exec()
    dialog.deleteLater()

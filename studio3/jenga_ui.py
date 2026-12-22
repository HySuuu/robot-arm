"""Review simulated feeder transfers without mutating the operator's project."""

from bisect import bisect_right
import json
from time import monotonic

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
)

from host.simulation.assembly import draw_model
from host.simulation.physics import Material
from host.simulation.workbench import Obstacle

from .alignment import describe, target
from .jenga import build
from .projects import atomic
from .vision_ui import Board, Worker


class TowerWorker(Worker):
    progress = Signal(int, int)


class Tower(QDialog):
    setting = False

    def __init__(self, w):
        super().__init__(w)
        self.cfg = w.cfg
        self.job = None
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.tick)
        self.setWindowTitle("Jenga • symulator podajnika")
        self.resize(1100, 680)
        root = QVBoxLayout(self)
        root.addWidget(
            QLabel("Jenga   /   75 × 25 × 15 mm   •   3 klocki na warstwę   •   symulacja offline")
        )
        panels = QHBoxLayout()
        root.addLayout(panels, 1)
        left = QVBoxLayout()
        panels.addLayout(left)
        form = QFormLayout()
        left.addLayout(form)
        self.inputs = []
        for i, (name, lo, hi, value) in enumerate(
            [
                ("Liczba klocków", 1, 9, 9),
                ("Masa [g]", 0.1, 500, 18),
                ("Tarcie µ", 0, 2, 0.45),
                ("Nacisk na szczękę [N]", 0, 10, 0.6),
                ("Min. zapas [mm]", 0, 25, 2),
            ]
        ):
            box = QDoubleSpinBox() if i else QSpinBox()
            box.setRange(lo, hi)
            if i:
                box.setSingleStep(0.05 if i in (2, 3) else 1)
            box.setValue(value)
            box.valueChanged.connect(self.clear)
            form.addRow(name, box)
            self.inputs.append(box)
        self.run = QPushButton("Zaplanuj wieżę")
        self.run.clicked.connect(self.compute)
        left.addWidget(self.run)
        self.steps = QListWidget()
        self.steps.currentRowChanged.connect(self.jump)
        left.addWidget(self.steps)
        self.save = QPushButton("Eksport raportu JSON")
        self.save.clicked.connect(self.export)
        left.addWidget(self.save)
        right = QVBoxLayout()
        panels.addLayout(right, 1)
        self.status = QLabel()
        right.addWidget(self.status)
        self.screen = Board(self)
        right.addWidget(self.screen, 1)
        row = QHBoxLayout()
        right.addLayout(row)
        self.play = QPushButton("Odtwórz")
        self.play.clicked.connect(self.toggle)
        row.addWidget(self.play)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.valueChanged.connect(self.display)
        self.slider.sliderPressed.connect(self.pause)
        row.addWidget(self.slider)
        self.detail = QLabel()
        right.addWidget(self.detail)
        root.addWidget(
            QLabel("Model tarcia i podparcia • równe masy • brak pomiaru nacisku z FSR • bez sterowania USB")
        )
        self.clear()

    def pause(self):
        self.timer.stop()
        self.play.setText("Odtwórz")

    def clear(self):
        self.pause()
        self.steps.clear()
        self.frames = []
        self.times = []
        self.report = None
        self.status.setText("Wybierz parametry chwytu i uruchom planowanie.")
        self.detail.clear()
        self.screen.original = None
        self.screen.setText("Podajnik • 1–9 klocków")
        for b in (self.play, self.save, self.slider):
            b.setEnabled(False)

    def compute(self):
        if self.job:
            self.job.requestInterruption()
            return
        self.clear()
        n, m, mu, f, minimum = [i.value() for i in self.inputs]
        material = Material(m / 1000, mu, f)
        for field in self.inputs:
            field.setEnabled(False)
        self.run.setText("Anuluj")
        self.job = TowerWorker(
            lambda cancel: build(self.cfg, n, material, minimum, cancel, self.job.progress.emit)
        )
        self.job.progress.connect(self.progress)
        self.job.finished.connect(self.ready)
        self.job.start()

    def progress(self, i, k):
        self.status.setText(f"Sprawdzam klocek {i} • pole {k}")

    def ready(self):
        job, self.job = self.job, None
        if not job:
            return
        job.deleteLater()
        self.run.setText("Zaplanuj wieżę")
        for field in self.inputs:
            field.setEnabled(True)
        if job.result is None or job.isInterruptionRequested():
            self.status.setText(job.error or "Anulowano")
            return
        self.preview(*job.result)

    def preview(self, trials, report):
        self.report = report
        remaining = {}
        if "sources" in report:
            self.setWindowTitle("Jenga • wieża z obrazu • offline")
            self.inputs[0].setValue(report["count"])
            self.report = report
            for field in self.inputs:
                field.setEnabled(False)
            self.run.hide()
            remaining = {
                s["id"]: Obstacle(**{k: v for k, v in s.items() if k != "id"}) for s in report["sources"]
            }
        offset = 0.0
        model = report.get("alignment")
        placed = [target(item["field"] - 1, model).obstacle() for item in report.get("initial", [])]
        self.ends = []
        for i, trial in enumerate(trials):
            key = report["steps"][i].get("id")
            if key is not None:
                del remaining[key]
            obstacles = placed + list(remaining.values())
            for t, q, brick in trial.frames:
                self.times.append(offset + t)
                self.frames.append((i, q, brick, obstacles))
            offset = self.times[-1]
            self.ends.append(len(self.frames) - 1)
            placed.append(target(trial.position, model).obstacle())
            reserve = trial.reason or f"{trial.reserve:.2f} mm"
            label = f"ID {key} → " if key is not None else ""
            self.steps.addItem(f"{i + 1}.   {label}Pole {trial.position + 1}   •   {reserve}")
        r = self.report
        self.status.setText(
            f"Ułożono {r['completed']}/{r['count']}   •   czas {offset:.2f} s   •   odrzucone próby {len(r['rejected'])}"
        )
        if r.get("initial"):
            self.status.setText(
                f"Na starcie {len(r['initial'])} • zaplanowano {len(trials)} • razem {r['completed']}/{r['count']}"
            )
        if model:
            self.status.setText(self.status.text() + "\n" + describe(model))
        for b in (self.play, self.save, self.slider):
            b.setEnabled(True)
        self.slider.setRange(0, len(self.frames) - 1)
        if "sources" in report and r["completed"] < r["count"]:
            self.status.setText("Plan częściowy • " + self.status.text())
        self.jump(len(trials) - 1)

    def jump(self, index):
        if index >= 0 and self.frames:
            self.pause()
            self.slider.setValue(self.ends[index])
            self.display()

    def display(self):
        if not self.frames:
            return
        at = self.slider.value()
        i, q, brick, placed = self.frames[at]
        self.steps.blockSignals(True)
        self.steps.setCurrentRow(i)
        self.steps.blockSignals(False)
        img, _ = draw_model(
            q,
            self.cfg,
            14,
            28,
            1.20 if "sources" in self.report else 1.48,
            prop=brick,
            objects=placed,
            wires=False,
        )
        self.screen.paint_frame(img)
        m = brick.material
        reserve = 2 * m.friction * m.normal_n - brick.peak_force_n
        state = brick.status
        if at == self.ends[i]:
            state = self.report["steps"][i]["error"] or "Odłożony"
        self.detail.setText(
            f"{self.times[at]:.2f} s   •   {state}   •   szczyt siły {brick.peak_force_n:.3f} N   •   zapas {reserve:+.3f} N   •   odbicia / kontakty {brick.impacts}"
        )

    def toggle(self):
        if self.timer.isActive():
            self.pause()
            return
        if self.slider.value() == len(self.frames) - 1:
            self.slider.setValue(0)
        self.origin = monotonic() - self.times[self.slider.value()]
        self.timer.start()
        self.play.setText("Pauza")

    def tick(self):
        i = bisect_right(self.times, monotonic() - self.origin) - 1
        self.slider.setValue(max(0, i))
        if i >= len(self.frames) - 1:
            self.pause()

    def export(self):
        path = QFileDialog.getSaveFileName(self, "Raport Jenga", "jenga.json", "JSON (*.json)")[0]
        if path:
            try:
                atomic(path, json.dumps(self.report, indent=2, ensure_ascii=False, allow_nan=False))
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Raport", str(exc))

    def done(self, code):
        self.pause()
        if self.job:
            self.job.requestInterruption()
            self.job.wait()
            self.job = None
        super().done(code)


def launch_tower(w):
    w.console.halt()
    dialog = Tower(w)
    dialog.exec()
    dialog.deleteLater()

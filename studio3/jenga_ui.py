"""Review simulated feeder transfers without mutating the operator's project."""

from bisect import bisect_right
from dataclasses import dataclass
import json
from pathlib import Path
from time import monotonic

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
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

from host.config.tools import require
from host.simulation.assembly import draw_model
from host.simulation.physics import Material
from host.simulation.stacking import Spread, read_set
from host.simulation.workbench import Obstacle

from .alignment import describe, nominal_frame, target
from .board import Board
from .jenga import build, capacity
from .projects import atomic
from .results import PlanStatus, tower
from .screens import Dialog
from .tasks import Worker

NOMINAL = (235, 215, 60)
ASSUMED = (150, 150, 150)


@dataclass(frozen=True)
class Assumed:
    """Klocek podany ręcznie, którego kamera nie widzi."""

    item: Obstacle
    bgr: tuple = ASSUMED

    def __getattr__(self, name):
        return getattr(self.item, name)


class TowerWorker(Worker):
    progress = Signal(int, int)


class Tower(Dialog):
    setting = False

    def __init__(self, w):
        super().__init__(w)
        self.cfg = w.cfg
        self.most = capacity(self.cfg)
        b = self.cfg.block
        self.job = None
        self.partial = False
        self.confirmed = True
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.tick)
        self.setWindowTitle("Jenga • symulator podajnika")
        self.resize(1100, 680)
        root = QVBoxLayout(self)
        root.addWidget(
            QLabel(
                f"Jenga   /   {b.length_mm:g} × {b.width_mm:g} × {b.height_mm:g} mm   •   3 klocki na warstwę"
                f"   •   zasięg {self.most // 3} warstw   •   symulacja offline"
            )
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
                ("Liczba klocków", 1, self.most, min(9, self.most)),
                ("Masa [g]", 0.1, 500, b.mass_g),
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
        self.pieces = None
        self.kit = QPushButton("Komplet klocków…")
        self.kit.setToolTip("Zmierzone masy i wymiary z pliku YAML, w kolejności podawania")
        self.kit.clicked.connect(self.load_kit)
        left.addWidget(self.kit)
        self.robust = QCheckBox("Kolejność odporna na błędy odłożenia")
        self.robust.toggled.connect(self.clear)
        left.addWidget(self.robust)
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
            QLabel("Model tarcia i podparcia • brak pomiaru nacisku z FSR • bez sterowania USB")
        )
        self.clear()

    def pause(self):
        self.timer.stop()
        self.play.setText("Odtwórz część planu" if self.partial else "Odtwórz")

    def clear(self):
        self.partial = False
        self.confirmed = True
        self.pause()
        self.steps.clear()
        self.frames = []
        self.marks = []
        self.times = []
        self.report = None
        self.status.setText("Wybierz parametry chwytu i uruchom planowanie.")
        self.detail.clear()
        self.screen.original = None
        self.screen.setText(f"Podajnik • 1–{self.most} klocków")
        for b in (self.play, self.save, self.slider):
            b.setEnabled(False)

    def load_kit(self):
        """Wczytuje komplet albo wraca do klocków nominalnych, gdy anulowano wybór."""
        path = QFileDialog.getOpenFileName(self, "Komplet klocków", "", "YAML (*.yaml *.yml)")[0]
        try:
            self.pieces = read_set(Path(path).read_text(encoding="utf-8"), self.cfg.block) if path else None
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            QMessageBox.warning(self, "Komplet klocków", str(exc))
            return
        self.kit.setText(f"Komplet: {len(self.pieces)} klocków" if self.pieces else "Komplet klocków…")
        self.inputs[1].setEnabled(not self.pieces)
        self.clear()

    def compute(self):
        if self.job:
            self.job.requestInterruption()
            return
        self.clear()
        n, m, mu, f, minimum = [i.value() for i in self.inputs]
        material = Material(m / 1000, mu, f)
        pieces, spread = self.pieces, Spread() if self.robust.isChecked() else None
        for field in (*self.inputs, self.kit, self.robust):
            field.setEnabled(False)
        self.run.setText("Anuluj")
        self.job = TowerWorker(
            lambda cancel: tower(
                *build(self.cfg, n, material, minimum, cancel, self.job.progress.emit, pieces=pieces, spread=spread)
            )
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
        for field in (*self.inputs, self.kit, self.robust):
            field.setEnabled(True)
        self.inputs[1].setEnabled(not self.pieces)
        if job.result is None or job.isInterruptionRequested():
            self.status.setText(job.error or "Anulowano")
            return
        self.preview(job.result)

    def preview(self, result):
        trials, report = result.data, result.report
        self.report = report
        remaining = {}
        if "sources" in report:
            self.setWindowTitle("Jenga • wieża z obrazu • offline")
            self.inputs[0].setValue(report["count"])
            self.report = report
            for field in self.inputs:
                field.setEnabled(False)
            for field in (self.run, self.kit, self.robust):
                field.hide()
            remaining = {
                s["id"]: Obstacle(**{k: v for k, v in s.items() if k != "id"}) for s in report["sources"]
            }
        offset = 0.0
        model = report.get("alignment")
        placed = []
        for item in report.get("initial", []):
            block = target(item["field"] - 1, model, self.cfg.block).obstacle()
            placed.append(block if item["visible_id"] is not None else Assumed(block))
        self.marks = [(nominal_frame(i, self.cfg.block), NOMINAL) for i in range(3)] if model else []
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
            placed.append(target(trial.position, model, self.cfg.block).obstacle())
            reserve = trial.reason or f"{trial.reserve:.2f} mm"
            label = f"ID {key} → " if key is not None else ""
            self.steps.addItem(f"{i + 1}.   {label}Pole {trial.position + 1}   •   {reserve}")
        r = self.report
        self.status.setText(
            f"Ułożono {r['completed']}/{r['count']}   •   czas {offset:.2f} s   •   odrzucone próby {len(r['rejected'])}"
        )
        if t := r.get("tolerance"):
            self.status.setText(
                self.status.text()
                + f"\nZ błędami odłożenia: stabilna w {t['stable']:.0%} prób, 5% prób ma zapas poniżej {t['p5_mm']:.1f} mm".replace(".", ",")
                + f"\nKlocek trafia nad krawędź sąsiada w {t['neighbour_hits']:.0%} prób • sprawdź gap_mm"
            )
        if r.get("initial"):
            self.status.setText(
                f"Na starcie {len(r['initial'])} • zaplanowano {len(trials)} • razem {r['completed']}/{r['count']}"
            )
        if model:
            self.status.setText(
                self.status.text() + "\n" + describe(model) + "\nRamka: pozycja nominalna. Szare klocki: podane ręcznie."
            )
        for b in (self.play, self.save, self.slider):
            b.setEnabled(True)
        self.slider.setRange(0, len(self.frames) - 1)
        self.partial = result.status is PlanStatus.PARTIAL
        self.confirmed = not self.partial
        if self.partial:
            left = ", ".join(f"ID {k}" for k in r.get("unplaced", []))
            self.status.setText(
                f"PLAN CZĘŚCIOWY • brakuje {r['missing']} z {r['count']}"
                + (f" ({left})" if left else "")
                + " • "
                + self.status.text()
            )
        self.pause()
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
            marks=self.marks,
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
        if not self.confirmed:
            r = self.report
            question = (
                f"Plan układa {r['completed']} z {r['count']} klocków i nie kończy wieży.\n"
                "Odtworzyć tylko tę część?"
            )
            answer = QMessageBox.question(
                self, "Plan częściowy", question, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            if answer != QMessageBox.Yes:
                return
            self.confirmed = True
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
            self.job.shutdown()
            self.job = None
        super().done(code)


def launch_tower(w):
    require(w.cfg.tool, "wieża")
    w.console.halt()
    dialog = Tower(w)
    dialog.exec()
    dialog.deleteLater()

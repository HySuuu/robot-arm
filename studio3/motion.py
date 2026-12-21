"""Planning tools for Studio. Work is isolated from live servo control."""

import math
from pathlib import Path

import numpy as np
from PySide6.QtCore import QThread
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
)

from host.simulation.workbench import SHAPES, Obstacle, read_scene

from .planner import Planner, curve, schedule

KINDS = {
    "Pick & Place": "pick",
    "Linia XYZ": "line",
    "Łuk przez punkt": "arc",
    "Krzywa Béziera": "bezier",
    "Objazd RRT-Connect": "rrt",
    "Mapa przestrzeni": "map",
}


class Compute(QThread):
    def __init__(self, cfg, options, objects):
        super().__init__()
        self.cfg, self.options, self.objects = cfg, options, objects
        self.error = ""
        self.result = None

    def compute(self):
        opt = self.options
        p = Planner(
            self.cfg, self.objects, opt["margin"], self.isInterruptionRequested, opt["weight"], tooling=True
        )
        kind = opt["kind"]
        a, b = opt["start"], opt["end"]
        if kind == "map":
            return np.array([[*point, load, float(ok)] for point, load, ok in p.cloud()])
        if kind == "pick":
            qs = p.pick(a, b, opt["width"], opt["roll"], opt["lift"])
            return schedule(p, qs, opt["width"])
        if kind == "rrt":
            qs = p.route(p.ik(a), p.ik(b))
        else:
            qs = p.path(curve(a, b, opt["control"], kind))
        return schedule(p, qs)

    def run(self):
        try:
            self.result = self.compute()
        except Exception as exc:  # noqa: BLE001 - worker forwards failures to dialog
            self.error = str(exc)


class Setup(QDialog):
    def __init__(self, w, mode):
        super().__init__(w)
        self.w = w
        self.setWindowTitle("Studio   /   Planowanie ruchu")
        self.job = None
        self.form = QFormLayout(self)
        self.mode = QComboBox()
        self.mode.addItems(list(KINDS))
        self.mode.setCurrentIndex(mode)
        self.form.addRow("Operacja", self.mode)
        self.source = QComboBox()
        self.source.addItem("Nowy klocek 75 × 25 × 15 mm", -1)
        for i, obj in enumerate(w.objects):
            if obj.kind == SHAPES[2]:
                self.source.addItem(f"Klocek {i + 1}   ({obj.x:.0f}, {obj.y:.0f})", i)
                if w.cad.active and not w.motion.job and w.cad.r.selected == f"Obiekt {i + 1}":
                    self.source.setCurrentIndex(self.source.count() - 1)
        self.form.addRow("Przedmiot", self.source)
        self.fields = {}

        def row(key, label, values, lo, hi):
            line = QHBoxLayout()
            self.fields[key] = []
            for i, x in enumerate(values):
                s = QDoubleSpinBox()
                s.setRange(lo, hi)
                s.setDecimals(2)
                s.setValue(x)
                if len(values) == 3:
                    s.setPrefix("XYZ"[i] + "  ")
                self.fields[key].append(s)
                line.addWidget(s)
            self.form.addRow(label, line)

        x = 125 if mode == 0 else 155
        row("start", "Start TCP [mm]", [x, -85, 2], -800, 800)
        row("end", "Cel TCP [mm]", [x, 85, 2], -800, 800)
        row("control", "Punkt krzywej [mm]", [185, 0, 42], -800, 800)
        row("lift", "Podniesienie [mm]", [42], 5, 250)
        row("margin", "Margines przeszkód [mm]", [5], 0, 100)
        row("weight", "Waga obciążenia", [0.5], 0, 5)
        self.demo = QCheckBox("Dodaj przeszkodę 24 × 24 × 80 mm w (155, 0)")
        self.form.addRow(self.demo)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setMinimumWidth(420)
        self.form.addRow(self.hint)
        self.go = QPushButton("Oblicz i pokaż")
        self.go.setObjectName("primary")
        self.go.clicked.connect(self.launch)
        self.cancel = QPushButton("Anuluj")
        self.cancel.clicked.connect(self.reject)
        self.form.addRow(self.cancel, self.go)
        self.mode.currentIndexChanged.connect(self.update_form)
        self.source.currentIndexChanged.connect(self.update_form)
        self.update_form()

    def update_form(self):
        kind = KINDS[self.mode.currentText()]
        pick = kind == "pick"
        self.source.setEnabled(pick)
        idx = self.source.currentData()
        for key, fields in self.fields.items():
            for s in fields:
                s.setEnabled(
                    key == "margin"
                    or (key == "weight" and kind in ("pick", "rrt"))
                    or (key == "start" and kind != "map" and (not pick or idx < 0))
                    or (key == "end" and kind != "map")
                    or (key == "control" and kind in ("arc", "bezier"))
                    or (key == "lift" and pick)
                )
        if pick and idx >= 0:
            item = self.w.objects[idx]
            for s, v in zip(self.fields["start"], [item.x, item.y, item.z + 2]):
                s.setValue(v)
        self.hint.setText(
            {
                "pick": "Start nad klockiem. Dla stołu ustaw Z = 2 mm. Chwyt pionowy, obrót razem z podstawą. Objazd dotyczy transportu.",
                "map": "Próbki kątów czterech osi. Kolor pokazuje obciążenie i kolizje. Widok wymaga OpenGL.",
                "rrt": "Planowanie między dwiema pozycjami TCP. Gdy droga jest wolna, używany jest bezpośredni ruch osi.",
            }.get(kind, "Pionowy chwytak. Trasa jest odrzucana po wykryciu kolizji.")
        )

    def launch(self):
        opts = {
            k: [s.value() for s in fields] if len(fields) > 1 else fields[0].value()
            for k, fields in self.fields.items()
        }
        opts.update(kind=KINDS[self.mode.currentText()], width=25, roll=90)
        objects = list(self.w.objects)
        if opts["kind"] == "pick" and self.source.currentData() >= 0:
            item = objects.pop(self.source.currentData())
            opts["roll"] = (math.degrees(math.atan2(item.y, item.x)) - item.yaw + 90) % 180
        if self.demo.isChecked():
            block = Obstacle(SHAPES[0], 155, 0, 0, 24, 24, 80, 0)
            if block not in objects:
                objects.append(block)
        self.job = Compute(self.w.cfg, opts, objects)
        self.job.finished.connect(self.complete)
        self.go.setEnabled(False)
        for obj in self.findChildren(QDoubleSpinBox) + [self.source, self.mode, self.demo]:
            obj.setEnabled(False)
        self.hint.setText("Obliczanie i kontrola kolizji…")
        self.job.start()

    def complete(self):
        if self.job.error:
            self.update_form()
            self.mode.setEnabled(True)
            self.demo.setEnabled(True)
            self.go.setEnabled(True)
            self.hint.setText(self.job.error)
        else:
            self.accept()

    def done(self, code):
        if self.job and self.job.isRunning():
            self.job.requestInterruption()
            self.job.wait()
        super().done(code)


class Motion:
    def __init__(self, w):
        self.w = w
        self.job = None
        self.payload = None
        self.trajectory = None
        self.cloud = None
        self.phase = ""
        self.label = ""
        m = w.menuBar().addMenu("Ruch")
        for i, title in enumerate(KINDS):
            m.addAction(title, lambda checked=False, index=i: self.open(index))
        m.addSeparator()
        m.addAction("Wczytaj przeszkody R2", lambda: w.guard(self.scene))
        self.replay = m.addAction("Odtwórz plan", self.play)
        self.copy = m.addAction("Kopiuj pozycje do sekwencji", self.copy_rows)
        self.export = m.addAction("Eksportuj próbki CSV", lambda: w.guard(self.write_csv))
        self.report = m.addAction("Wynik planowania", self.details)
        m.addAction("Wyczyść podgląd", self.clear)
        self.clear()

    @property
    def objects(self):
        return self.job.objects if self.job else self.w.objects

    @property
    def path(self):
        return self.trajectory.xyz if self.trajectory else ()

    def scene(self):
        path = QFileDialog.getOpenFileName(self.w, "Przeszkody", "", "R2 (*.json)")[0]
        if path:
            objs = read_scene(Path(path))
            self.clear()
            self.w.objects = objs
            self.w.enter()

    def clear(self):
        if self.job:
            self.w.stop()
        self.job = self.payload = self.trajectory = self.cloud = None
        self.phase = ""
        self.label = ""
        for a in [self.replay, self.copy, self.report, self.export]:
            a.setEnabled(False)
        self.w.refresh.start()

    def open(self, mode):
        self.w.stop()
        dialog = Setup(self.w, mode)
        if dialog.exec():
            self.show(dialog.job)
        dialog.deleteLater()

    def show(self, job):
        self.clear()
        w = self.w
        self.job = job
        w.options["stl"].setChecked(True)
        w.options["focus"].setChecked(False)
        w.options["cloud"].setChecked(False)
        w.cad.explode.setChecked(False)
        w.enter()
        w.draw()
        self.report.setEnabled(True)
        self.export.setEnabled(True)
        if job.options["kind"] == "map":
            self.cloud = job.result
            ok = self.cloud[:, 4].sum()
            self.label = f"Mapa   •   {int(ok)} / {len(self.cloud)} próbek bez kolizji"
            if w.cad.active:
                w.cad.preset("Izometria")
                w.cad.r.camera.span = 1320
                w.cad.r.camera.center = np.array([80.0, 0.0, 170.0])
            else:
                QMessageBox.information(w, "Mapa", self.label + "\nDo wizualizacji włącz OpenGL.")
            w.refresh.start()
        else:
            self.trajectory = job.result
            self.replay.setEnabled(True)
            self.copy.setEnabled(True)
            t = self.trajectory
            self.label = f"{'Objazd RRT' if t.detour else 'Trasa'}   •   {len(t.rows)} pozycji   •   {t.duration:.2f} s   •   {t.peak:.1f} kgf·cm"
            if w.cad.active:
                w.cad.preset("Perspektywa")
            if not self.play():
                return
        w.statusBar().showMessage(self.label, 9000)

    def write_csv(self):
        path = QFileDialog.getSaveFileName(self.w, "Dane symulacji", "ruch.csv", "CSV (*.csv)")[0]
        if path:
            header, table = self.table()
            np.savetxt(path, table, delimiter=";", fmt="%.6f", header=header, comments="", encoding="utf-8")

    def table(self):
        if self.cloud is not None:
            return "x_mm;y_mm;z_mm;bark_kgf_cm;bez_kolizji", self.cloud
        rows = []
        t = 0
        for (i, q, dt), xyz in zip(self.trajectory.samples, self.path):
            rows.append([t, i + 1, *q, *xyz])
            t += dt
        return "t_s;wezel;os1_deg;os2_deg;os3_deg;os4_deg;os5_deg;os6_deg;x_mm;y_mm;z_mm", np.array(rows)

    def details(self):
        QMessageBox.information(
            self.w,
            "Plan",
            self.label + f"\nMargines {self.job.options['margin']:g} mm\nModel offline. Kontrola próbkowana.",
        )

    def copy_rows(self):
        if (
            QMessageBox.question(
                self.w,
                "Sekwencja",
                "Zastąpić sekwencję pozycjami planu? Zachowamy czasy węzłów bez animacji klocka.",
            )
            == QMessageBox.Yes
        ):
            times = [self.w.delay / 1000] + [0.0] * (len(self.trajectory.rows) - 1)
            for i, _, dt in self.trajectory.samples:
                if i + 1 < len(times):
                    times[i + 1] += dt
            self.w.edit_rows([list(q) for q in self.trajectory.rows], times)
            self.w.enter("Sekwencja")

    def play(self):
        self.w.enter()

        def stream(frames):
            for (index, _, _), (q, dt) in zip(self.trajectory.samples, frames, strict=True):
                self.phase = self.trajectory.phase(index)
                self.payload = self.trajectory.held(index, q, self.w.cfg)
                yield q, dt

        return self.w.play(((q, dt) for _, q, dt in self.trajectory.samples), stream, collision=False)

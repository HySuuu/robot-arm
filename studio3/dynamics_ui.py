"""Trajectory diagnostics without hardware access."""

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .dynamics import MODELS, NAMES, study
from .projects import atomic
from .screens import Dialog
from .tasks import Worker

INK = ("#62b0ff", "#37d7aa", "#ffbe57", "#ea86e9")


class Plot(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(190)
        self.data = None
        self.index = 0

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#101c29"))
        if self.data is None:
            p.end()
            return
        times, values = self.data
        w, h = self.width() - 70, self.height() - 44
        ceiling = max(120, float(values.max()) * 1.08)
        xs = 52 + w * times / max(1e-8, times[-1])

        def y(v):
            return int(14 + h * (1 - v / ceiling))

        p.setRenderHint(QPainter.Antialiasing)
        for level in (0, 50, 100, ceiling):
            p.setPen(QColor("#fd7272" if level == 100 else "#8ea3ba"))
            p.drawLine(52, y(level), 52 + w, y(level))
            p.drawText(4, y(level) + 4, f"{level:.0f}%")
        for vals, color in zip(values.T, INK):
            p.setPen(QPen(QColor(color), 2))
            # Retain short peaks on long recordings.
            peaks = np.zeros(w + 1)
            np.maximum.at(peaks, np.clip(np.rint(xs - 52).astype(int), 0, w), vals)
            path = np.unique(np.clip(np.rint(xs - 52).astype(int), 0, w))
            prev = None
            for i in path:
                pt = (int(i) + 52, y(peaks[i]))
                if prev:
                    p.drawLine(*prev, *pt)
                prev = pt
        p.setPen(QColor("white"))
        x = int(xs[self.index])
        p.drawLine(x, 12, x, 14 + h)
        p.drawText(52, h + 34, "0 s")
        p.drawText(w - 22, h + 34, f"{times[-1]:.2f} s")
        p.end()


class Dynamics(Dialog):
    def __init__(self, w):
        super().__init__(w)
        self.setWindowTitle("Dynamika sekwencji • offline")
        self.resize(960, 570)
        self.w = w
        self.job = None
        self.result = None
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel("Ładunek [g] i przykładowe progi momentów [kgf·cm]")
        )
        fields = QHBoxLayout()
        layout.addLayout(fields)
        self.inputs = []
        for i, (label, value) in enumerate(zip(("Ładunek", *NAMES), (18, 5, 10, 10, 5))):
            fields.addWidget(QLabel(label))
            box = QDoubleSpinBox()
            box.setRange(0.0 if not i else 0.1, 5000 if not i else 200)
            box.setValue(value)
            box.valueChanged.connect(self.clear)
            fields.addWidget(box)
            self.inputs.append(box)
        options = QHBoxLayout()
        layout.addLayout(options)
        options.addWidget(QLabel("Model"))
        self.model = QComboBox()
        for key, title in MODELS.items():
            self.model.addItem(title, key)
        self.model.setToolTip("Bezwładność przekładni i tarcie są założeniami z sekcji drives w config.yaml")
        self.model.currentIndexChanged.connect(self.clear)
        options.addWidget(self.model)
        options.addWidget(QLabel("Ładunek po chwycie na szerokości"))
        self.width = QDoubleSpinBox()
        self.width.setRange(0, w.cfg.gripper.w_max)
        self.width.setSuffix(" mm")
        self.width.setSpecialValueText("stały")
        self.width.setToolTip("Masa pojawia się po zamknięciu szczęk do tej szerokości i znika po ich otwarciu")
        self.width.valueChanged.connect(self.clear)
        options.addWidget(self.width)
        options.addStretch(1)
        self.head = QLabel()
        layout.addWidget(self.head)
        self.plot = Plot()
        layout.addWidget(self.plot, 1)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.valueChanged.connect(self.inspect)
        layout.addWidget(self.slider)
        self.detail = QLabel()
        layout.addWidget(self.detail)
        self.detail.setMinimumHeight(122)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.controls = []
        for title, fn in [
            ("Analizuj sekwencję", self.compute),
            ("Największe obciążenie", self.peak),
            ("Porównaj spowolnienie", self.toggle),
            ("Eksport CSV", self.save),
        ]:
            b = QPushButton(title)
            b.clicked.connect(fn)
            buttons.addWidget(b)
            self.controls.append(b)
        layout.addWidget(
            QLabel(
                "Analiza nie zmienia czasów projektu. Bez kontroli kolizji, siły chwytu i pomiarów sprzętowych."
            )
        )
        self.clear()

    def clear(self):
        self.result = None
        self.plot.data = None
        self.plot.update()
        self.head.setText(
            "Dodaj pozycje w panelu Sekwencja."
            if not self.w.rows
            else f"Pozycji w sekwencji • {len(self.w.rows)}"
        )
        self.detail.clear()
        self.slider.setEnabled(False)
        for b in self.controls[1:]:
            b.setEnabled(False)
        self.controls[2].setText("Porównaj spowolnienie")
        self.controls[0].setEnabled(bool(self.w.rows))

    def compute(self):
        if self.job:
            return
        self.clear()
        self.controls[0].setEnabled(False)
        self.head.setText("Obliczanie obciążeń…")
        for b in (*self.inputs, self.model, self.width):
            b.setEnabled(False)
        mass, *limits = [b.value() for b in self.inputs]
        args = (self.w.cfg, list(self.w.q), [list(q) for q in self.w.rows], list(self.w.times), mass, limits)
        extra = dict(model=self.model.currentData(), width=self.width.value() or None)
        self.job = Worker(lambda cancel: study(*args, cancel=cancel, **extra))
        self.job.finished.connect(self.ready)
        self.job.start()

    def ready(self):
        job, self.job = self.job, None
        if not job:
            return
        job.deleteLater()
        for b in (*self.inputs, self.model, self.width):
            b.setEnabled(True)
        self.controls[0].setEnabled(True)
        if job.result is None:
            self.head.setText(job.error)
            return
        self.result = job.result
        self.scale = 1.0
        self.slider.setEnabled(True)
        self.slider.setRange(0, len(self.result.dt) - 1)
        self.controls[1].setEnabled(True)
        self.controls[2].setEnabled((self.result.factor or 0) > 1)
        self.controls[3].setEnabled(True)
        self.refresh()

    def toggle(self):
        self.scale = self.result.factor if self.scale == 1 else 1.0
        self.controls[2].setText("Wróć do oryginału" if self.scale > 1 else "Porównaj spowolnienie")
        self.refresh()

    def refresh(self):
        r = self.result
        times, self.total = r.series(self.scale)
        self.plot.data = times, 100 * np.abs(self.total) / r.thresholds
        factor = r.factor
        note = (
            "Spowolnienie niewystarczające • sprawdź statykę"
            if factor is None
            else f"Minimalny mnożnik czasu ×{factor:.3f}"
        )
        count = int(np.sum(self.plot.data[1].max(axis=1) > 100 + 1e-7))
        self.head.setText(
            f"Czas {r.dt.sum() * self.scale:.2f} s    •    Próbki ponad próg {count}/{len(times)}    •    {note}"
        )
        self.peak()

    def peak(self):
        self.slider.setValue(int(np.argmax(self.plot.data[1].max(axis=1))))
        self.inspect()

    def inspect(self):
        if not self.plot.data:
            return
        i = self.slider.value()
        self.plot.index = i
        self.plot.update()
        times, percent = self.plot.data
        r = self.result
        rows = [
            f"<table cellspacing='4'><tr><th>{times[i]:.3f} s</th><th>°/s</th><th>°/s²</th>"
            "<th>Statyka</th><th>Bezwładność</th><th>Tarcie</th><th>Suma [kgf·cm]</th><th>Próg [%]</th><th>Faza</th></tr>"
        ]
        for j, (color, name) in enumerate(zip(INK, NAMES)):
            v = r.speed[i, j] / self.scale
            a = r.acceleration[i, j] / self.scale**2
            phase = "hamowanie" if v * a < -1e-6 else "rozpędzanie" if v * a > 1e-6 else "—"
            rows.append(
                f"<tr><td style='color:{color}'><b>{name}</b></td><td>{v:+.1f}</td><td>{a:+.1f}</td>"
                f"<td>{r.static[i, j]:+.2f}</td><td>{r.inertia[i, j] / self.scale**2:+.2f}</td>"
                f"<td>{r.dry[i, j] + r.viscous[i, j] / self.scale:+.2f}</td>"
                f"<td>{self.total[i, j]:+.2f}</td><td><b>{percent[i, j]:.1f}%</b></td><td>{phase}</td></tr>"
            )
        self.detail.setText("".join(rows) + f"</table>Ładunek w tej chwili: {r.load[i]:g} g")

    def save(self):
        path = QFileDialog.getSaveFileName(self, "Dynamika", "dynamika.csv", "CSV (*.csv)")[0]
        if path:
            try:
                atomic(path, self.result.csv(self.scale))
            except (OSError, ValueError) as e:
                QMessageBox.warning(self, "CSV", str(e))

    def done(self, code):
        if self.job:
            self.job.shutdown()
            self.job = None
        super().done(code)


def launch_dynamics(w):
    w.console.halt()
    dialog = Dynamics(w)
    dialog.exec()
    dialog.deleteLater()

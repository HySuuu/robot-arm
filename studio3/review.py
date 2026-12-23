"""Przegląd odrzuconej trasy: suwak od początku ruchu do pierwszej kolizji."""

import json

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout

from host.simulation.scene import geometry

from .export import write
from .screens import Dialog


def report(error):
    """Zapis trasy do JSON. Kąty serw w stopniach, czas w sekundach."""
    return dict(
        opis=str(error),
        kolizja=error.conflict.report(),
        obiekty=[
            dict(
                srodek_mm=[float(v) for v in o.box[0]],
                osie=[[float(v) for v in row] for row in o.box[1]],
                polwymiary_mm=[float(v) for v in o.box[2]],
            )
            for o in error.objects
        ],
        kolumny=["t_s", *(f"os{i}_deg" for i in range(1, 7))],
        trasa=[[round(t, 4), *(round(float(v), 4) for v in q)] for q, t, _ in error.samples],
    )


class Review(Dialog):
    """Okno niemodalne, więc model można obracać i przybliżać. Zamknięcie przywraca pozycję."""

    def __init__(self, w, error):
        super().__init__(w)
        self.w, self.error = w, error
        self.origin = list(w.q)
        self.xyz = np.array([geometry(q, w.cfg)[0][-1] for q, *_ in error.samples])
        self.setWindowTitle("Studio   /   Kolizja na trasie")
        self.setAttribute(Qt.WA_DeleteOnClose)
        box = QVBoxLayout(self)
        self.title = QLabel(error.conflict.text())
        self.title.setWordWrap(True)
        self.title.setMinimumWidth(420)
        box.addWidget(self.title)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, len(error.samples) - 1)
        box.addWidget(self.slider)
        self.detail = QLabel()
        box.addWidget(self.detail)
        line = QHBoxLayout()
        self.jump = QPushButton("Przejdź do kolizji")
        self.jump.setObjectName("primary")
        self.jump.clicked.connect(lambda: self.slider.setValue(self.slider.maximum()))
        self.save = QPushButton("Zapisz trasę…")
        self.save.clicked.connect(lambda: w.guard(self.export))
        for button in (self.jump, self.save):
            line.addWidget(button)
        box.addLayout(line)
        self.slider.setValue(self.slider.maximum())
        self.slider.valueChanged.connect(self.display)

    def display(self, _=0):
        i = self.slider.value()
        q, t, load = self.error.samples[i]
        at_end = i == self.slider.maximum()
        self.detail.setText(f"{t:.2f} s   •   próbka {i + 1} / {len(self.error.samples)}")
        self.w.motion.expose(q, load, self.error.conflict.text() if at_end else "Trasa odrzucona")
        if self.w.cad.active:
            pair = self.error.conflict.pair if at_end else ()
            names = [n for n in pair if n in self.w.cad.r.names]
            self.w.cad.r.selected = names[0] if names else None

    def export(self):
        path = QFileDialog.getSaveFileName(self, "Trasa z kolizją", "kolizja.json", "JSON (*.json)")[0]
        if path:
            write(path, [json.dumps(report(self.error), ensure_ascii=False, indent=1).encode()])

    def done(self, code):
        self.w.motion.conceal(self)
        super().done(code)

"""Qt controls for the existing R2 offline scene and gesture recordings."""

from math import ceil
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from host.simulation.show import jenga, plan, read_moves, sample
from host.simulation.workbench import read_scene


def playback(rows, cfg):
    timed = plan(rows, cfg)
    for a, b in zip(timed, timed[1:]):
        n = ceil(b[0] * 25)
        for k in range(n):
            yield sample([a, b], k * b[0] / n)[1], b[0] / n
    yield timed[-1][1:], 0.04


def install(w):
    view = w.menuBar().addMenu("Widok")
    w.options = {}
    w.objects = []

    def option(name, key, default):
        a = view.addAction(name)
        a.setCheckable(True)
        a.setChecked(w.settings.value("view/" + key, default, type=bool))

        def update(checked):
            w.settings.setValue("view/" + key, checked)
            w.refresh.start()

        a.toggled.connect(update)
        w.options[key] = a

    for args in [
        ("Model STL", "stl", True),
        ("Osprzęt", "equipment", True),
        ("Przewody", "wires", True),
        ("Ostrzeżenia stref", "zones", True),
        ("Zbliżenie chwytaka", "focus", False),
        ("Zasięg R2", "cloud", False),
        ("IK nagrania dłoni", "ik", False),
    ]:
        option(*args)

    def home():
        w.cad.preset("Perspektywa")
        w.view.az, w.view.el, w.view.zoom = 35, 24, 1.18
        w.options["focus"].setChecked(False)
        w.refresh.start()

    view.addAction("Przywróć kamerę", home)
    menu = w.menuBar().addMenu("Symulacja R2")

    def demo(rows):
        w.motion.clear()
        w.enter()
        w.play(playback(rows, w.cfg))

    def choose(scene):
        p = QFileDialog.getOpenFileName(w, "Plik R2", "", "JSON (*.json)")[0]
        if not p:
            return
        if scene:
            w.motion.clear()
            w.objects = read_scene(Path(p))
            w.options["stl"].setChecked(True)
            w.enter()
        else:
            demo(read_moves(Path(p), w.cfg))

    def clear():
        w.motion.clear()
        w.objects = []
        w.refresh.start()

    menu.addAction("Pokaż ruch Jenga", lambda: w.guard(lambda: demo(jenga(w.cfg))))
    menu.addAction("Odtwórz sekwencję JSON R2", lambda: w.guard(lambda: choose(False)))
    menu.addAction("Wczytaj przeszkody R2", lambda: w.guard(lambda: choose(True)))
    menu.addAction("Usuń przeszkody", clear)

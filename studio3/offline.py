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
    view = w.commands.menu("Widok")
    w.options = {}
    w.objects = []

    def option(name, key, default):
        def update(checked):
            w.settings.setValue("view/" + key, checked)
            w.refresh.start()

        checked = w.settings.value("view/" + key, default, type=bool)
        w.options[key] = w.commands.add("view." + key, name, None, view, checked=checked, toggled=update)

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
        w.view.zoom = 1.18

    w.commands.add("view.home", "Przywróć kamerę", home, view)
    menu = w.commands.menu("Symulacja R2")

    def demo(rows):
        w.motion.clear()
        w.enter()
        w.play(playback(rows, w.cfg))

    def choose(scene):
        p = QFileDialog.getOpenFileName(w, "Plik R2", "", "JSON (*.json)")[0]
        if not p:
            return
        if scene:
            objects = read_scene(Path(p))  # błędny plik nie usuwa bieżącej sceny
            w.motion.clear()
            w.objects = objects
            w.options["stl"].setChecked(True)
            w.enter()
        else:
            demo(read_moves(Path(p), w.cfg))

    def clear():
        w.motion.clear()
        w.objects = []
        w.refresh.start()

    w.commands.add("r2.jenga", "Pokaż ruch Jenga", lambda: demo(jenga(w.cfg)), menu)
    w.commands.add("r2.sequence", "Odtwórz sekwencję JSON R2", lambda: choose(False), menu)
    w.commands.add("scene.load", "Wczytaj przeszkody R2", lambda: choose(True), menu)
    w.commands.add("scene.clear", "Usuń przeszkody", clear, menu)

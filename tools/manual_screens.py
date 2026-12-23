"""Zrzuty Studio 3 do instrukcji obsługi. Okna otwiera i wypełnia ten program, port USB pozostaje zamknięty.

python -m tools.manual_screens docs/img
"""

import argparse
import os
from pathlib import Path
import sys
from time import monotonic, sleep

from tools.ui_check import launch

SCREEN = 1500, 900


def wait(app, done, seconds, what):
    end = monotonic() + seconds
    while not done():
        if monotonic() > end:
            raise TimeoutError(what)
        app.processEvents()
        sleep(0.01)


def take(folder):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from studio3.balance_ui import Balance
    from studio3.bench import Bench
    from studio3.jenga_ui import Tower
    from studio3.motion import Setup
    from studio3.stations import find
    from studio3.vision_ui import Vision
    from studio3.window import Studio

    app = QApplication([])
    app.setStyle("Fusion")
    folder = Path(folder)
    w = Studio(QSettings(str(folder / "zrzuty.ini"), QSettings.IniFormat))
    w.confirm = lambda: True
    w.theme(False)
    w.show()
    w.resize(1400, 780)

    def save(window, name):
        for _ in range(4):
            app.processEvents()
        path = folder / f"studio_{name}.png"
        if not window.grab().save(str(path)):
            raise OSError(f"Nie zapisano {path}")
        print(path, flush=True)

    w.objects[:] = find("Przeniesienie z przeszkodą", w.cfg).objects
    w.layouts.apply("Wszystkie panele")
    rest = list(w.cfg.rest_angles)
    w.edit_rows([rest, [60, 90, 100, 80, 90, 90], [120, 90, 100, 80, 90, 90]])
    w.pose([70, 80, 100, 70, 90, 60])
    w.enter()
    wait(app, lambda: w.cad.r is not None, 30, "OpenGL nie wystartował")
    w.cad.preset("Perspektywa")
    w.cad.r.camera.span = 620
    w.draw()
    save(w, "okno")

    plan = Setup(w, 0)
    plan.show()
    save(plan, "ruch")
    plan.source.setCurrentIndex(plan.source.findData(0))
    plan.launch()
    wait(app, lambda: not plan.job.isRunning(), 180, "Planowanie trwało za długo")
    app.processEvents()
    if plan.job.error:
        raise RuntimeError(plan.job.error)
    w.motion.show(plan.job)
    frames = 0
    while w.timer.isActive() and frames < 60:
        app.processEvents()
        sleep(0.01)
        frames += 1
    save(w, "trasa")
    w.stop()

    w.flow.open()
    editor = w.flow.editor
    for op in ("Powtórz", "Oś", "Czekaj"):
        editor.add(op)
    editor.change(lambda: editor.function.arrange())
    editor.canvas.whole()
    save(editor, "program")
    editor.close()

    tower = Tower(w)
    tower.inputs[0].setValue(3)
    tower.show()
    tower.compute()
    wait(app, lambda: not tower.job, 240, "Planowanie wieży trwało za długo")
    tower.slider.setValue(tower.slider.maximum())
    save(tower, "wieza")
    tower.close()

    for name, make in (("statyka", Balance), ("kamera", Vision), ("serwis", Bench)):
        window = make(w)
        window.show()
        if name == "kamera":
            window.example()
        if name == "statyka":
            window.compute()
            wait(app, lambda w=window: not w.worker, 240, "Mapa obciążeń trwała za długo")
        save(window, name)
        window.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Zrzuty Studio 3 do instrukcji.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--take", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    args.folder.mkdir(parents=True, exist_ok=True)
    folder = args.folder.resolve()
    if args.take:
        take(folder)
        os._exit(0)  # bez zamykania okien z pytaniami o zapis
    done = launch(
        folder, [("ekran", 0, 0, *SCREEN, 1.0)], "-m", "tools.manual_screens", str(folder), "--take"
    )
    for name in ("monitory.json", "zrzuty.ini"):
        (folder / name).unlink(missing_ok=True)
    print(done.stdout, end="")
    if done.returncode:
        print(done.stderr.strip()[-1500:], file=sys.stderr)
    return done.returncode


if __name__ == "__main__":
    raise SystemExit(main())

from dataclasses import asdict
import json
from pathlib import Path
import sys

from PySide6.QtWidgets import QApplication

from . import __version__
from .window import Studio


def main():
    app = QApplication(sys.argv)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    from PySide6.QtCore import QSettings

    if "--verify" in sys.argv:
        from PySide6.QtWidgets import QMessageBox

        from .release import verify

        try:
            count = verify(Path(sys.executable).parent)
        except (OSError, ValueError, RuntimeError) as exc:
            QMessageBox.critical(None, "Błąd pakietu", str(exc))
            sys.exit(1)
        QMessageBox.information(None, "Studio", f"Sprawdzono {count} plików. Wszystkie zgodne.")
        return
    window = Studio(QSettings("smoke.ini", QSettings.IniFormat) if "--smoke" in sys.argv else None)
    window.show()
    if "--template" in sys.argv[:-1]:
        # Nazwa wbudowana, np. „Mata i pojemniki”, albo ścieżka pliku.
        from .stations import find

        name = sys.argv[sys.argv.index("--template") + 1]
        window.guard(lambda: window.arranger.load(find(name, window.cfg)))
    if "--smoke" in sys.argv:
        from host.simulation.assembly import assembly

        assembly(window.q, window.cfg)
        window.enter()
        window.draw()
        window.write("smoke.robotarm")
        window.load("smoke.robotarm")
        from .vision import identify
        from .watch import board_demo, locate

        frame = board_demo()
        objects, _ = identify(frame, locate(frame), False, wide=True)
        if len(objects) != 3:
            raise RuntimeError("Niepoprawna detekcja platformy")
        from .checker import CollisionChecker

        # Sprawdza też, czy pakiet EXE zawiera bibliotekę FCL.
        if CollisionChecker(window.cfg).clearance(window.cfg.rest_angles)[0] <= 0:
            raise RuntimeError("Niepoprawna kontrola odstępów")
        window.close()
        Path("smoke.json").write_text(json.dumps(asdict(window.build)), encoding="utf-8")
        Path("smoke.ok").write_text(__version__, encoding="ascii")
        return
    if "--festival" in sys.argv:
        from PySide6.QtCore import QTimer

        from .festival import Festival

        show = Festival(window)
        show.setModal(True)
        show.showFullScreen()
        QTimer.singleShot(0, lambda: show.start(0))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

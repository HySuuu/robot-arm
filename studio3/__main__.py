import sys

from PySide6.QtWidgets import QApplication

from . import __version__
from .window import Studio


def main():
    app = QApplication(sys.argv)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    from PySide6.QtCore import QSettings

    window = Studio(QSettings("smoke.ini", QSettings.IniFormat) if "--smoke" in sys.argv else None)
    window.show()
    if "--smoke" in sys.argv:
        from host.simulation.assembly import assembly

        assembly(window.q, window.cfg)
        window.enter()
        window.draw()
        window.write("smoke.robotarm")
        window.load("smoke.robotarm")
        window.close()
        return
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

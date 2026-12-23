"""Sprawdza okna Studio 3 na małych ekranach i przy skalowaniu, bez prawdziwego monitora.

python -m tools.ui_check raport
python -m tools.ui_check raport --screen 1366x768@125

Zapisuje zrzuty obu motywów i listę obciętych elementów. Kod wyjścia 1 oznacza problem.
Czcionki i ramki okien na Windows są inne, dlatego nie zastępuje to próby na docelowym komputerze.
"""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SCREENS = ("1366x768@100", "1366x768@125", "1366x768@150", "1920x1080@200", "1280x720@125")
TASKBAR = 48  # px logicznych zabieranych przez pasek zadań


def read(text):
    found = re.fullmatch(r"(\d{3,5})x(\d{3,5})@(\d{2,3})", text)
    if not found or not 100 <= int(found[3]) <= 300:
        raise ValueError(f"Podaj ekran jako 1366x768@125, skala od 100 do 300: {text}")
    return tuple(map(int, found.groups()))


def config(*screens):
    """Opis monitorów dla wtyczki offscreen: (nazwa, x, y, szerokość, wysokość logiczna, skala)."""
    keys = ("name", "x", "y", "width", "height", "dpr")
    return {
        "screens": [dict(zip(keys, s), logicalDpi=96, logicalBaseDpi=96) for s in screens],
        "synchronousWindowSystemEvents": True,
        "windowFrameMargins": True,
    }


def launch(folder, screens, *command):
    """Uruchamia Pythona w osobnym procesie z podanymi monitorami."""
    (Path(folder) / "monitory.json").write_text(json.dumps(config(*screens)), encoding="utf-8")
    # Ścieżka względna, bo dwukropek w C: rozdziela argumenty wtyczki.
    env = {
        **os.environ,
        "QT_QPA_PLATFORM": "offscreen:configfile=monitory.json",
        "LIBGL_ALWAYS_SOFTWARE": "1",
    }
    env.update(PYTHONPATH=str(ROOT), PYTHONIOENCODING="utf-8")
    env.pop("QT_SCALE_FACTOR", None)
    return subprocess.run(
        [sys.executable, *command], env=env, cwd=folder, capture_output=True, encoding="utf-8", timeout=300
    )


def windows(w):
    """Okna pomocnicze otwierane z menu bez wczytywania plików."""
    from studio3.balance_ui import Balance
    from studio3.bench import Bench
    from studio3.dynamics_ui import Dynamics
    from studio3.festival import Festival
    from studio3.flow_ui import Editor
    from studio3.ik_ui import Solutions
    from studio3.jenga_ui import Tower
    from studio3.lab import Lab
    from studio3.motion import Setup
    from studio3.scene_ui import Objects, Section
    from studio3.tool_ui import Profiles, Wizard
    from studio3.vision_ui import Vision

    yield "bloki", lambda: w.console
    for name, kind in dict(
        statyka=Balance, serwis=Bench, dynamika=Dynamics, pokaz=Festival, ik=Solutions, wieza=Tower,
        program=lambda w: Editor(w.flow), fizyka=Lab, narzedzia=Profiles, obiekty=Objects, kreator=Wizard, wizja=Vision,
    ).items():  # fmt: skip
        yield name, lambda k=kind: k(w)
    yield "przekroj", lambda: Section(w.cad)
    for mode in range(3):
        yield f"ruch{mode + 1}", lambda m=mode: Setup(w, m)


def cramped(window):
    """Przyciski, pola i podpisy mniejsze niż ich tekst."""
    from PySide6.QtWidgets import QAbstractButton, QAbstractSpinBox, QComboBox, QLabel

    for kind in (QAbstractButton, QAbstractSpinBox, QComboBox, QLabel):
        for item in window.findChildren(kind):
            if not item.isVisible() or not item.text() if hasattr(item, "text") else not item.isVisible():
                continue
            need = item.minimumSizeHint()
            if item.width() < need.width() or item.height() < need.height():
                text = item.text() if hasattr(item, "text") else type(item).__name__
                yield f"{text[:40]!r}: {item.width()}×{item.height()} zamiast {need.width()}×{need.height()}"


def inspect(folder, name):
    """Działa w procesie potomnym. Zwraca listę problemów."""
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from studio3.window import Studio

    app = QApplication([])
    app.setStyle("Fusion")
    folder = Path(folder)
    w = Studio(QSettings(str(folder / f"{name}.ini"), QSettings.IniFormat))
    area = w.screen().availableGeometry()
    problems = []

    def look(window, title):
        app.processEvents()
        app.processEvents()
        if not area.contains(window.frameGeometry()):
            problems.append(f"{title}: okno wystaje poza ekran {window.frameGeometry().getRect()}")
        problems.extend(f"{title}: {row}" for row in cramped(window))
        window.grab().save(str(folder / f"{name}-{title}.png"))

    for dark in (True, False):
        w.theme(dark)
        suffix = "" if dark else "-jasny"
        w.show()
        w.welcome()
        look(w, "start" + suffix)
        w.layouts.apply("Wszystkie panele")
        w.draw()
        look(w, "okno" + suffix)
        if w.view.width() < 240 or w.view.height() < 200:
            problems.append(f"okno: podgląd ma tylko {w.view.width()}×{w.view.height()}")
        for title, make in windows(w):
            d = make()
            d.show()
            look(d, title + suffix)
            d.close()
    return problems


def run(folder, screen):
    width, height, scale = read(screen)
    name = f"{width}x{height}-{scale}"
    size = round(width * 100 / scale), round(height * 100 / scale) - TASKBAR
    done = launch(
        folder,
        [("ekran", 0, 0, *size, scale / 100)],
        "-m",
        "tools.ui_check",
        str(Path(folder).resolve()),
        "--inspect",
        name,
    )
    lines = [s for s in done.stdout.splitlines() if s.startswith("[")]
    if done.returncode or not lines:
        raise RuntimeError(f"{screen}: {done.stderr.strip()[-600:]}")
    return json.loads(lines[-1])


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("folder", type=Path)
    parser.add_argument("--screen", action="append", help="Rozdzielczość i skala, np. 1366x768@125")
    parser.add_argument("--inspect", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    args.folder.mkdir(parents=True, exist_ok=True)
    if args.inspect:
        print(json.dumps(inspect(args.folder, args.inspect), ensure_ascii=True), flush=True)
        os._exit(0)  # bez zamykania okien z pytaniami o zapis
    bad = 0
    for screen in args.screen or SCREENS:
        try:
            problems = run(args.folder.resolve(), screen)
        except (ValueError, RuntimeError, OSError) as exc:
            parser.error(str(exc))
        bad += len(problems)
        print(f"{screen}: " + (f"{len(problems)} uwag" if problems else "bez uwag"))
        print("".join(f"  {p}\n" for p in problems), end="")
    if bad:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

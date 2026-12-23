"""Długa sesja Studio 3: pamięć, procesor, uchwyty, płynność okna i błędy.

python -m tools.long_session raport --minutes 60
python -m tools.long_session raport --minutes 60 --cpu

Program w kółko odtwarza nagranie, zmienia widok i motyw, zapisuje i wczytuje projekt oraz otwiera
okna analiz. Port USB pozostaje zamknięty. Na końcu tracemalloc szuka miejsc, które gromadzą pamięć.
"""

import argparse
import csv
import gc
from itertools import islice
import json
from pathlib import Path
import platform
import sys
from time import monotonic, sleep
import tracemalloc

import numpy as np

SAMPLE_S = 5
SETTLE = 0.25  # początkowa część sesji, w której zapełniają się pamięci podręczne
TRACE_CYCLES = 3
PART = 45  # klatek przykładowego nagrania w jednym cyklu


def trend(minutes, values):
    """Wzrost na godzinę: mediana nachyleń wszystkich par, odporna na pojedyncze skoki."""
    x, y = np.asarray(minutes, float), np.asarray(values, float)
    i, j = np.triu_indices(len(x), 1)
    use = x[j] > x[i]
    if not use.any():
        return 0.0
    return float(np.median((y[j] - y[i])[use] / (x[j] - x[i])[use]) * 60)


def evaluate(rows, errors, limit_mb_h):
    """Ocena sesji z próbek (minuta, cykl, rss_mb, cpu_proc, watki, uchwyty, przerwa_ms)."""
    data = np.asarray(rows, float)
    if len(data) < 8:
        raise ValueError("Za krótka sesja, potrzeba co najmniej 8 próbek")
    late = data[data[:, 0] >= data[-1, 0] * SETTLE]
    growth = trend(late[:, 0], late[:, 2])
    report = dict(
        minuty=round(float(data[-1, 0]), 1),
        cykle=int(data[-1, 1]),
        rss_poczatek_mb=round(float(late[0, 2]), 1),
        rss_koniec_mb=round(float(late[-1, 2]), 1),
        rss_max_mb=round(float(data[:, 2].max()), 1),
        wzrost_mb_h=round(growth, 1),
        cpu_srednio_proc=round(float(late[:, 3].mean()), 1),
        watki=[int(late[0, 4]), int(late[-1, 4])],
        uchwyty=[int(late[0, 5]), int(late[-1, 5])],
        przerwa_p95_ms=round(float(np.percentile(late[:, 6], 95)), 1),
        przerwa_max_ms=round(float(late[:, 6].max()), 1),
        bledy=list(errors),
    )
    issues = []
    if errors:
        issues.append(f"błędy w trakcie: {len(errors)}")
    if growth > limit_mb_h:
        issues.append(f"pamięć rośnie o {growth:.1f} MB na godzinę")
    if trend(late[:, 0], late[:, 5]) > 10:
        issues.append("przybywa otwartych plików lub uchwytów")
    if trend(late[:, 0], late[:, 4]) > 2:
        issues.append("przybywa wątków")
    return dict(report, uwagi=issues)


class Session:
    def __init__(self, folder):
        import psutil
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication

        from studio3.window import Studio

        self.app = QApplication.instance() or QApplication(sys.argv[:1])
        self.app.setStyle("Fusion")
        self.process = psutil.Process()
        self.folder, self.errors, self.rows, self.gap, self.cycle = folder, [], [], 0.0, 0
        self.w = Studio(QSettings(str(folder / "ustawienia.ini"), QSettings.IniFormat))
        self.w.confirm = lambda: True  # pytania o zapis zatrzymałyby próbę
        self.w.failed.connect(self.errors.append)
        self.w.resize(1280, 760)
        self.w.show()
        self.w.enter()
        self.demo = Path(__file__).resolve().parents[1] / "tests/data/przyklad_dlon.npy"
        self.start = self.last = monotonic()
        self.next = self.start + SAMPLE_S

    def spin(self, done, timeout):
        """Obsługuje zdarzenia okna i mierzy najdłuższą przerwę między nimi."""
        end = monotonic() + timeout
        while not done():
            now = monotonic()
            self.gap = max(self.gap, (now - self.last) * 1000)
            self.last = now
            self.app.processEvents()
            if now >= self.next:
                self.sample()
            if now > end:
                self.errors.append(f"Cykl {self.cycle}: przekroczony czas {timeout:.0f} s")
                return
            sleep(0.002)

    def pause(self, seconds):
        end = monotonic() + seconds
        self.spin(lambda: monotonic() >= end, seconds + 60)

    def sample(self):
        p = self.process
        handles = p.num_handles() if sys.platform == "win32" else p.num_fds()
        self.rows.append([(monotonic() - self.start) / 60, self.cycle, p.memory_info().rss / 2**20,
                          p.cpu_percent(), p.num_threads(), handles, self.gap])  # fmt: skip
        self.gap, self.next = 0.0, monotonic() + SAMPLE_S

    def dialog(self, name):
        """Otwiera okno tak jak z menu i zamyka je po chwili."""
        from PySide6.QtCore import QTimer

        def close():
            box = self.app.activeModalWidget()
            if box is not None:
                box.close()

        timer = QTimer(self.w, singleShot=True, interval=500)
        timer.timeout.connect(close)
        timer.start()
        self.w.commands[name].trigger()
        timer.deleteLater()
        self.last = monotonic()

    def run_cycle(self):
        """Jeden pokaz: odtworzenie, obrót, motyw, projekt i okna analiz."""
        from host.simulation.playback import sequence

        w = self.w
        self.cycle += 1
        w.change(w.q, w.cfg.rest_angles)
        first = self.cycle % 4 * PART
        part = islice(sequence(self.demo, w.gesture_cfg, bool(self.cycle % 2)), first, first + PART)
        seconds = w.play(part)
        self.last = monotonic()  # kontrola trasy przed startem blokuje okno, to nie przycięcie odtwarzania
        self.pause(0.1)
        self.spin(lambda: not w.timer.isActive(), 60 + 5 * seconds)
        w.theme(self.cycle % 2 == 0)
        path = self.folder / "sesja.robotarm"
        w.write(path)
        w.load(path)
        self.pause(0.5)
        w.projects.close(w.projects.index)
        for name in ("mechanics.balance", "mechanics.dynamics", "motion.ik"):
            self.dialog(name)
            self.pause(0.2)

    def close(self):
        self.w.close()
        self.app.processEvents()


def leaks(session, cycles=TRACE_CYCLES):
    """Miejsca, w których po kolejnych cyklach przybywa pamięci Pythona [kB]."""
    tracemalloc.start()
    try:
        session.run_cycle()
        gc.collect()
        before = tracemalloc.take_snapshot()
        for _ in range(cycles):
            session.run_cycle()
        gc.collect()
        after = tracemalloc.take_snapshot()
    finally:
        tracemalloc.stop()
    skip = [tracemalloc.Filter(False, tracemalloc.__file__), tracemalloc.Filter(False, __file__)]
    rows = after.filter_traces(skip).compare_to(before.filter_traces(skip), "lineno")
    total = sum(r.size_diff for r in rows) / 1024
    return dict(cykle=cycles, razem_kb=round(total, 1), miejsca=[
        dict(miejsce=f"{Path(r.traceback[0].filename).name}:{r.traceback[0].lineno}", kb=round(r.size_diff / 1024, 1))
        for r in rows[:10] if r.size_diff > 1024
    ])  # fmt: skip


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("folder", type=Path, help="Folder na raport")
    parser.add_argument("--minutes", type=float, default=60)
    parser.add_argument("--cpu", action="store_true", help="Widok CPU zamiast OpenGL")
    parser.add_argument("--limit", type=float, default=30, help="Dopuszczalny wzrost pamięci [MB na godzinę]")
    args = parser.parse_args(argv)
    if not 10 <= args.minutes <= 1440 or not args.limit > 0:
        parser.error("Czas od 10 do 1440 minut, limit dodatni.")
    args.folder.mkdir(parents=True, exist_ok=True)
    if args.cpu:
        sys.argv.append("--cpu")
    session = Session(args.folder)
    try:
        while monotonic() - session.start < args.minutes * 60:
            session.run_cycle()
        report = evaluate(session.rows, session.errors, args.limit)
        report["renderer"] = "OpenGL" if session.w.cad.active else "CPU"
        report["pamiec_python"] = leaks(session)
    finally:
        session.close()
    from host.build_info import read

    report.update(commit=read().short, system=platform.platform(), python=platform.python_version())
    (args.folder / "sesja.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    with (args.folder / "sesja.csv").open("w", encoding="utf-8-sig", newline="") as file:
        out = csv.writer(file, delimiter=";")
        out.writerow(["minuta", "cykl", "rss_mb", "cpu_proc", "watki", "uchwyty", "przerwa_ms"])
        out.writerows([round(float(v), 2) for v in row] for row in session.rows)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 1 if report["uwagi"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

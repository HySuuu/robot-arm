"""Historia próbek widocznych w Studio. Bez obrazu z kamery."""

from collections import deque
import csv
from time import monotonic
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from host.ui.workbench import buttons, section

HEADER = ["czas_s", "tryb", "stop", "fps", "fsr", "wiek_pos_ms", "ostrzezenie"] + [
    f"{key}_{i}" for key in ("cel_deg", "uno_zadane_deg", "predkosc_celu_deg_s") for i in range(6)
]


class History:
    def __init__(self):
        self.rows = deque(maxlen=6000)
        self.events = deque(maxlen=60)
        self.start = monotonic()

    def add(self, angles, state, warning="", stopped=False, fps=None, status=None):
        now = monotonic()
        t = now - self.start
        prev = self.rows[-1] if self.rows else None
        dt = t - prev[0] if prev else 0
        speed = [None] * 6
        if prev and prev[1] == state and 0.001 < dt < 1:
            speed = [(a - b) / dt for a, b in zip(angles, prev[7:13])]
        age = max(0, now - status.timestamp) if status and state == "USB" else None
        fresh = age is not None and age < 1
        row = [
            t,
            state,
            int(stopped),
            fps,
            status.fsr if fresh else None,
            age * 1000 if age is not None else None,
            warning,
            *angles,
            *(status.angles if fresh else [None] * 6),
            *speed,
        ]
        if not prev or (state, stopped, warning) != (prev[1], prev[2], prev[6]):
            self.events.append(f"{t:.1f} s   {state}   {'STOP' if stopped else ''} {warning}")
        self.rows.append(row)

    def report(self):
        fps = [r[3] for r in self.rows if r[3] is not None]
        force = [r[4] for r in self.rows if r[4] is not None]
        return {
            "probki": len(self.rows),
            "czas_s": self.rows[-1][0] - self.rows[0][0] if self.rows else 0,
            "srednia_fps": sum(fps) / len(fps) if fps else None,
            "probki_ponizej_20_fps": sum(v < 20 for v in fps),
            "maks_fsr": max(force, default=None),
            "probki_z_ostrzezeniem": sum(bool(r[6]) for r in self.rows),
            "probki_usb_bez_swiezej_pozycji": sum(r[1] == "USB" and r[13] is None for r in self.rows),
            "zdarzenia": list(self.events),
        }

    def save(self, path):
        with open(path, "w", encoding="utf-8-sig", newline="") as out:
            writer = csv.writer(out, delimiter=";")
            writer.writerow(HEADER)
            writer.writerows(self.rows)


class Diagnostics:
    def __init__(self, app):
        self.app = app
        self.history = History()
        self.panel = p = section(app, "Dane", "Diagnostyka")
        self.axis = ttk.Combobox(
            p, state="readonly", values=[j.name for j in app.cfg.joints] + ["FSR", "FPS"]
        )
        self.axis.current(0)
        self.axis.pack(fill="x")
        self.axis.bind("<<ComboboxSelected>>", lambda _: self.refresh())
        self.plot = tk.Canvas(p, width=320, height=145, bg="#0f1923", highlightthickness=0)
        self.plot.pack(fill="x", pady=6)
        self.info = tk.StringVar()
        ttk.Label(p, textvariable=self.info, wraplength=325).pack(anchor="w")
        self.events = tk.Listbox(p, height=7, exportselection=False)
        self.events.pack(fill="x", pady=6)
        buttons(p, ("Eksport CSV", self.export), ("Raport", self.report), ("Wyczyść", self.clear))
        ttk.Label(
            p,
            wraplength=325,
            text="Zadane przez Uno (POS) to kąty wysłane do serw, nie pomiar wałów. Wiek POS opisuje świeżość danych. Wykres pokazuje ostatnie 180 próbek.",
        ).pack(pady=5)

    def clear(self):
        self.history = History()
        self.refresh()

    def report(self):
        import json
        from pathlib import Path

        name = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Raport", "*.json")])
        if name:
            try:
                Path(name).write_text(
                    json.dumps(self.history.report(), ensure_ascii=False, indent=2), encoding="utf-8"
                )
            except OSError as exc:
                messagebox.showerror("Raport", str(exc))

    def export(self):
        name = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if name:
            try:
                self.history.save(name)
            except OSError as exc:
                messagebox.showerror("CSV", str(exc))

    def refresh(self):
        self.plot.delete("all")
        self.events.delete(0, tk.END)
        for event in reversed(self.history.events):
            self.events.insert(tk.END, event)
        rows = list(self.history.rows)[-180:]
        if not rows:
            self.info.set("Brak próbek")
            return
        i = self.axis.current()
        series = [7 + i, 13 + i] if i < 6 else [4 if i == 6 else 3]
        limit = 180 if i < 6 else 1023 if i == 6 else max(60, max(r[3] or 0 for r in rows))
        for y in (10, 70, 130):
            self.plot.create_line(0, y, 360, y, fill="#293d53")
        for idx, color in zip(series, ("#52e0ad", "#ffbe61")):
            prev = None
            for n, row in enumerate(rows):
                if row[idx] is None:
                    prev = None
                    continue
                point = (8 + 304 * n / max(1, len(rows) - 1), 130 - 120 * row[idx] / limit)
                if prev:
                    self.plot.create_line(*prev, *point, fill=color, width=2)
                prev = point
        r = rows[-1]

        def fmt(value):
            return "—" if value is None else f"{value:.1f}"

        summary = f"{len(self.history.rows)} próbek   •   {r[1]}\nFPS {fmt(r[3])}    FSR {fmt(r[4])}    Wiek POS {fmt(r[5])} ms"
        if i < 6:
            summary += f"\nCel (zielony) {fmt(r[7 + i])}°   Zadane przez Uno (żółty) {fmt(r[13 + i])}°\nZmiana celu {fmt(r[19 + i])} °/s"
        self.info.set(summary)

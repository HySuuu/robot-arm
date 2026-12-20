"""Osobna scena sortowania w Studio, bez wysyłania komend."""

from time import monotonic
import tkinter as tk
from tkinter import ttk

from host.simulation.sorting import inspect_moves, schedule
from host.ui.festival import MatPanel
from host.ui.workbench import buttons, section
from host.vision.sorting import example, scan


class Sorting(MatPanel):
    preview_height = 225

    def __init__(self, app):
        self.app = app
        self.original = self.image = self.timer = self.calibration = None
        self.corners = []
        self.blocks = []
        p = self.panel = section(app, "Sortuj", "Sortowanie • offline")
        buttons(p, ("Demo", self.demo), ("Zdjęcie", self.load), ("Kamera", self.capture))
        ttk.Label(
            p,
            text="Mata 240 × 300 mm • zacznij w lewym górnym rogu i klikaj zgodnie z ruchem zegara.",
            wraplength=310,
        ).pack()
        self.preview = tk.Label(
            p, text="Wybierz obraz lub demo", bg="#101923", fg="white", bd=0, highlightthickness=0
        )
        self.preview.pack(pady=4)
        self.preview.bind("<Button-1>", self.click)
        buttons(p, ("Od nowa", self.reset), ("Użyj kalibracji", self.reuse))
        self.listbox = tk.Listbox(p, height=5, width=42)
        self.listbox.pack(fill="x")
        buttons(
            p,
            ("Kolor", lambda: self.start(False)),
            ("Kształt", lambda: self.start(True)),
            ("STOP", self.stop),
        )
        self.info = tk.StringVar(value="Elementy 12–50 mm, wysokość 15 mm. Do 2 sztuk na grupę.")
        ttk.Label(p, textvariable=self.info, wraplength=315).pack(pady=6)
        ttk.Label(
            p, text="Pola od lewej • czerwony, zielony, niebieski\nlub koło, kwadrat, prostokąt."
        ).pack()

    def demo(self):
        if self.ready():
            self.stop()
            self.image, self.corners = example()
            self.analyze(remember=False)

    def analyze(self, remember=True):
        self.blocks = []
        self.listbox.delete(0, tk.END)
        self.blocks, marked = scan(self.image, self.corners)
        if remember:
            self.calibration = (self.image.shape[:2], self.corners.copy())
        self.picture(marked)
        for i, b in enumerate(self.blocks, 1):
            self.listbox.insert(tk.END, f"{i}  {b.color} • {b.shape}  ({b.x:.0f}, {b.y:.0f}) mm")
        self.info.set(
            f"Wykryto {len(self.blocks)}. Sprawdź położenia i wybierz kryterium."
            if self.blocks
            else "Kalibracja gotowa. Brak elementów. Wczytaj nowy obraz i użyj kalibracji."
        )

    def reuse(self):
        if self.original is not None or not self.ready():
            return
        if self.image is None or not self.calibration or self.image.shape[:2] != self.calibration[0]:
            self.info.set("Najpierw wskaż cztery narożniki obrazu o tej samej rozdzielczości.")
            return
        self.corners = self.calibration[1].copy()
        try:
            self.analyze()
        except ValueError as exc:
            self.info.set(str(exc))

    def stop(self):
        if self.timer is not None:
            self.app.root.after_cancel(self.timer)
            self.timer = None
        if self.original is not None:
            self.app.objects = self.original
            self.original = None
            self.app.prop = None
            self.app.trail.clear()
            self.app.draw()
            self.info.set("Przywrócono scenę.")

    def start(self, by_shape):
        if not self.ready():
            return
        self.stop()
        try:
            self.moves = schedule(self.blocks, self.app.cfg, by_shape)
        except ValueError as exc:
            self.info.set(str(exc))
            return
        self.app.pause()
        self.app.stream = None
        self.original = self.app.objects
        self.checks = inspect_moves(self.moves)
        self.checked = 0
        self.check()

    def check(self):
        self.timer = None
        if not self.ready():
            self.stop()
            return
        try:
            for _ in range(4):
                i, t = next(self.checks)
                self.checked += 1
            self.info.set(f"Kontrola STL • element {i}/{len(self.moves)} • {self.checked} próbek")
            self.timer = self.app.root.after(1, self.check)
        except (ValueError, OSError) as exc:
            self.stop()
            self.info.set(str(exc))
        except StopIteration:
            self.index = 0
            self.app.stl.set(True)
            self.app.focus.set(False)
            self.app.trail.clear()
            self.elapsed = 0
            self.last = monotonic()
            self.tick()

    def tick(self):
        self.timer = None
        app = self.app
        if not self.ready() or not app.stl.get():
            self.stop()
            return
        now = monotonic()
        move = self.moves[self.index]
        self.elapsed = min(move.duration, self.elapsed + min(0.15, now - self.last))
        self.last = now
        angles, app.prop = move.frame(self.elapsed)
        app.objects = move.others
        for v, a in zip(app.values, angles):
            v.set(a)
        app.record()
        app.draw()
        if app.has_warning or not app.stl.get():
            self.info.set("Przerwano • " + app.warning.get())
            return
        dst = move.target
        self.info.set(
            f"{self.index + 1}/{len(self.moves)} • {dst.color} • {dst.shape} → ({dst.x}, {dst.y}) mm"
        )
        if self.elapsed >= move.duration:
            self.index += 1
            if self.index == len(self.moves):
                self.info.set(
                    f"Ułożono {self.index} • kontrola STL {self.checked} próbek • STOP przywraca scenę"
                )
                return
            self.elapsed = 0
        self.timer = app.root.after(25, self.tick)

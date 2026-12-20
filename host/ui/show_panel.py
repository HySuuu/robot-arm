import json
from pathlib import Path
from time import monotonic
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from host.simulation.assembly import assembly, risks
from host.simulation.collision import checkpoints
from host.simulation.physics import Material, Transfer
from host.simulation.show import (
    Stats,
    jenga,
    motion_duration,
    plan,
    read_moves,
    release_early,
    sample,
    validate,
)


class ShowPanel:
    def __init__(self, app):
        self.app = app
        self.moves = []
        self.rows = None
        self.timer = None
        self.width = None
        self.stats = Stats()
        panel = ttk.Frame(app.tabs, padding=10)
        app.tabs.add(panel, text="Pokaz")
        self.panel = panel

        def buttons(items):
            bar = ttk.Frame(panel)
            bar.pack(fill="x", pady=3)
            for title, fn in items:
                ttk.Button(bar, text=title, command=fn).pack(side="left", expand=True, fill="x")

        ttk.Label(panel, text="TFNiS  /  Symulacja offline", font=("Arial", 14, "bold")).pack()
        buttons([("Pokaz TFNiS", self.festival), ("Zatrzymaj", self.stop)])
        buttons([("Boki 25 mm", lambda: self.start(25)), ("Czoła 75 mm", lambda: self.start(75))])
        self.trial = ttk.Combobox(panel, state="readonly", width=33,
                                  values=("Zwykły chwyt", "Słaby chwyt", "Upuść podczas przenoszenia"))
        self.trial.current(0)
        self.trial.pack()
        ttk.Separator(panel).pack(fill="x", pady=8)
        ttk.Label(
            panel, text="Ustaw suwaki w zakładce Symulator,\npotem dodaj pozycję tutaj. Czas w s."
        ).pack()
        self.duration = tk.StringVar(value="1.5")
        ttk.Entry(panel, textvariable=self.duration).pack(fill="x")
        buttons([("Dodaj", self.add), ("Usuń", self.remove), ("Odtwórz", self.start)])
        self.listbox = tk.Listbox(panel, height=6, bg="#101923", fg="white", exportselection=False)
        self.listbox.pack(fill="x")
        buttons([("Wczytaj JSON", lambda: self.file(False)), ("Zapisz JSON", lambda: self.file(True))])
        buttons([("Sprawdź trasę JSON", self.inspect)])
        self.info = tk.StringVar(value="Gotowy • bez połączenia USB")
        ttk.Label(panel, textvariable=self.info, wraplength=310, padding=6).pack()
        buttons([("Wyzeruj statystyki", self.clear)])

    def clear(self):
        self.stop()
        self.stats = Stats()
        self.info.set("Statystyki wyzerowane")

    def refresh(self):
        self.listbox.delete(0, tk.END)
        for i, row in enumerate(self.moves):
            label = f"{row[0]:g}s" if i else "Start"
            self.listbox.insert(tk.END, label + "   " + "  ".join(f"{a:.0f}°" for a in row[1:]))
        self.listbox.see(tk.END)

    def add(self):
        self.stop()
        try:
            row = [float(self.duration.get().replace(",", ".")), *[v.get() for v in self.app.values[:6]]]
            validate([row, row] if not self.moves else self.moves + [row], self.app.cfg)
        except ValueError as exc:
            return messagebox.showerror("Pozycja", str(exc))
        self.moves.append(row)
        self.refresh()

    def remove(self):
        self.stop()
        for i in self.listbox.curselection():
            self.moves.pop(i)
        self.refresh()

    def file(self, save):
        self.stop()
        dialog = filedialog.asksaveasfilename if save else filedialog.askopenfilename
        name = dialog(defaultextension=".json", filetypes=[("Sekwencja", "*.json")])
        if not name:
            return
        try:
            if save:
                data = validate(self.moves, self.app.cfg)
                Path(name).write_text(json.dumps(data, indent=2), encoding="utf-8")
            else:
                self.moves = read_moves(Path(name), self.app.cfg)
                self.refresh()
        except (ValueError, OSError, RecursionError) as exc:
            messagebox.showerror("Sekwencja", str(exc))

    def inspect(self):
        self.stop()
        try:
            rows = plan(self.moves, self.app.cfg)
        except ValueError as exc:
            return messagebox.showerror("Kontrola trasy", str(exc))
        points = enumerate(checkpoints(rows), 1)

        def batch():
            self.timer = None
            try:
                for _ in range(5):
                    point = next(points, None)
                    if point is None:
                        self.info.set("Bez ostrzeżeń w próbkach co maks. 3° • kontrola orientacyjna")
                        return
                    count, (time, angles) = point
                    pairs = risks(assembly(angles, self.app.cfg)[0], self.app.objects)
                    if pairs:
                        self.info.set(f"Ryzyko przy {time:.2f} s • " + " / ".join(pairs[0]))
                        return
            except (OSError, ValueError) as exc:
                self.info.set(str(exc))
                return
            self.info.set(f"Sprawdzono {count} pozycji")
            self.timer = self.app.root.after(5, batch)

        batch()

    def stop(self):
        if self.timer is not None:
            self.app.root.after_cancel(self.timer)
            self.timer = None
        self.repeat = False
        if self.rows is not None:
            self.rows = None
            self.app.prop = None
            self.app.draw()

    def festival(self):
        self.app.root.attributes("-fullscreen", True)
        self.app.home_view()
        self.app.equipment.set(True)
        self.start(25, True)

    def start(self, width=None, repeat=False, reverse=False):
        app = self.app
        if app.live.session is not None or app.tabs.select() != str(self.panel):
            return
        self.stop()
        app.pause()
        app.stream = None
        try:
            requested = jenga(app.cfg, reverse, width) if width else self.moves
            trial = self.trial.current() if width and not repeat else 0
            if trial == 2:
                requested = release_early(requested)
            self.rows = plan(requested, app.cfg)
            self.total = motion_duration(self.rows)
            self.adjusted = sum(b[0] > a[0] for a, b in zip(requested, self.rows))
        except ValueError as exc:
            return messagebox.showerror("Pokaz", str(exc))
        self.transfer = None
        if width:
            material = Material(normal_n=0.1) if trial == 1 else Material()
            self.transfer = Transfer(self.rows, app.cfg, width, material)
        self.width = width
        self.repeat = repeat
        self.reverse = reverse
        app.stl.set(True)
        app.focus.set(False)
        app.trail.clear()
        self.previous = None
        self.elapsed = 0
        self.last = monotonic()
        self.tick()

    def tick(self):
        self.timer = None
        app = self.app
        if app.live.session is not None or app.tabs.select() != str(self.panel) or not app.stl.get():
            self.stop()
            return
        now = monotonic()
        delta = min(0.2, now - self.last, self.total - self.elapsed)
        self.last = now
        self.elapsed += delta
        phase, angles = sample(self.rows, self.elapsed if self.elapsed < self.total else float("inf"))
        for var, x in zip(app.values, angles):
            var.set(x)
        if self.width:
            app.prop = self.transfer.view(self.elapsed, angles)
        app.record()
        app.draw()
        if not app.stl.get():
            self.stop()
            return
        tip = app.trail[-1]
        s = self.stats
        s.observe(self.previous, tip, app.has_warning)
        self.previous = tip
        s.seconds += delta
        done = phase == len(self.rows)
        s.runs += int(done)
        title = f"Jenga {self.width} mm" if self.width else "Sekwencja"
        if self.width:
            result = app.prop.status
            if done:
                success = app.prop.placed(self.rows[-1][1])
                result = "Odłożono" if success else f"Nieudana próba • {result}"
                if not success:
                    self.repeat = False
            title += f" • {result}"
        if self.adjusted:
            title += f" • Wydłużono {self.adjusted} • Plan {self.total:.2f} s"
        state = "Koniec" if done else f"Ruch {phase}/{len(self.rows) - 1}"
        self.info.set(
            f"{title}  •  {state}\nUkończone przebiegi: {s.runs}\nCzas symulacji: {s.seconds:.1f} s\nDroga końcówki: {s.distance:.0f} mm\nKlatki z ostrzeżeniem: {s.warnings}"
        )
        if not done:
            self.timer = app.root.after(25, self.tick)
        elif self.repeat:
            self.timer = app.root.after(900, lambda: self.start(self.width, True, not self.reverse))

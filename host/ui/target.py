"""Panel zadawania punktu w przestrzeni roboczej."""

import json
from time import monotonic
import tkinter as tk
from tkinter import filedialog, ttk

from host.ik import forward_kinematics_from_servos
from host.simulation.loads import shoulder_load
from host.simulation.show import motion_duration, sample
from host.simulation.target import pick_xy, route_plan, trace_plan
from host.ui.workbench import buttons, field, section


class Target:
    def __init__(self, app):
        self.app = app
        self.timer = None
        self.path = []
        self.blocked = False
        self.panel = p = section(app, "Cel XYZ", "Cel chwytaka • offline")
        ttk.Label(p, text="Kliknij model na wysokości Z lub wpisz cel.").pack(anchor="w")
        self.via = []
        self.fields = [
            field(p, label, v)
            for label, v in [("X [mm]", 180), ("Y [mm]", 0), ("Z [mm]", 60), ("Pochylenie [°]", -90)]
        ]
        self.listing = ttk.Combobox(p, state="readonly", width=33)
        self.listing.pack(fill="x", pady=2)
        self.refresh()
        buttons(
            p, ("+ Punkt", self.add), ("Usuń", self.remove), ("JSON", lambda: self.check(export=True))
        )
        buttons(p, ("Z góry", self.top), ("Sprawdź", self.check))
        buttons(p, ("Symuluj", lambda: self.check(True)), ("STOP", self.stop))
        self.info = tk.StringVar(value="Turkus • trasa TCP. Czerwony • wykryty kontakt.")
        ttk.Label(p, textvariable=self.info, wraplength=305).pack(anchor="w", pady=9)
        ttk.Label(
            p,
            text="Pola wyznaczają koniec trasy. Przeguby • kontrola co 3° lub częściej • offline.",
            wraplength=300,
        ).pack(anchor="w")

        self.chart = tk.Canvas(p, width=310, height=132, bg="#102131", highlightthickness=0)
        self.chart.pack(pady=4)
        self.loads = []

    def point(self):
        return tuple(float(f.get().replace(",", ".")) for f in self.fields)

    def refresh(self):
        labels = [f"{i}.  {x:g}, {y:g}, {z:g} mm  /  {a:g}°" for i, (x, y, z, a) in enumerate(self.via, 1)]
        self.listing.configure(values=labels)
        if labels:
            self.listing.current(len(labels) - 1)
        else:
            self.listing.set("Bez punktów pośrednich")

    def add(self):
        if not self.ready():
            return
        self.stop()
        try:
            point = self.point()
            if len(self.via) >= 198:
                raise ValueError("Limit 198 punktów pośrednich.")
            route_plan(self.app.cfg, [v.get() for v in self.app.values[:6]], [point])
        except ValueError as exc:
            self.info.set(str(exc))
            return
        self.via.append(point)
        self.refresh()
        self.info.set("Dodano punkt pośredni. Teraz wskaż kolejny cel.")

    def remove(self):
        index = self.listing.current()
        if self.ready() and index >= 0:
            self.stop()
            self.via.pop(index)
            self.refresh()
            self.info.set("Usunięto punkt. Sprawdź zmienioną trasę.")

    def save(self):
        name = filedialog.asksaveasfilename(
            parent=self.app.root, defaultextension=".json", filetypes=[("Program", "*.json")]
        )
        if name:
            with open(name, "w", encoding="utf-8") as file:
                json.dump(self.rows, file, allow_nan=False)
            self.info.set("Zapisano trasę. Wczytaj JSON w Programie.")

    def plot(self):
        c = self.chart
        c.delete("all")
        if not self.loads:
            return
        peak = max(abs(v) for _, v in self.loads)
        c.create_text(10, 15, text=f"Bark   •   maksimum |M|   {peak:.2f} kgf·cm", anchor="w", fill="#eff7ff")
        c.create_line(12, 75, 298, 75, fill="#55758b", dash=(4, 3))
        pts = [(12 + 286 * t / self.duration, 75 - 40 * v / max(peak, 0.01)) for t, v in self.loads]
        if len(pts) > 1:
            c.create_line(*pts, fill="#ff975b" if self.blocked else "#5ae1c9", width=2)
        c.create_text(12, 121, text="0 s", anchor="w", fill="#b1c9db")
        c.create_text(298, 121, text=f"{self.duration:.2f} s", anchor="e", fill="#b1c9db")

    def ready(self):
        return self.app.live.session is None and self.app.tabs.select() == str(self.panel)

    def top(self):
        self.app.stl.set(True)
        self.app.focus.set(False)
        self.app.orient(0, 85)

    def click(self, event):
        app = self.app
        if not self.ready() or not hasattr(app, "press_xy"):
            return
        if max(abs(event.x - app.press_xy[0]), abs(event.y - app.press_xy[1])) > 4:
            return
        try:
            if app.focus.get() or not app.stl.get():
                raise ValueError("Wybierz pełny widok STL.")
            w, h = app.photo.width(), app.photo.height()
            u = (event.x - (app.view.winfo_width() - w) / 2) * 860 / w
            v = (event.y - (app.view.winfo_height() - h) / 2) * 640 / h
            z = float(self.fields[2].get().replace(",", "."))
            x, y = pick_xy(u, v, z, app.values[6].get(), app.values[7].get(), app.zoom, app.equipment.get())
            for f, n in zip(self.fields, (x, y)):
                f.set(f"{n:.2f}")
            self.check()
        except ValueError as exc:
            self.info.set(str(exc))

    def stop(self):
        if self.timer is not None:
            self.app.root.after_cancel(self.timer)
            self.timer = None
            self.info.set("Przerwano symulację celu.")
        self.blocked = False
        self.loads.clear()
        self.chart.delete("all")
        if self.path:
            self.path = []
            self.app.draw()

    def check(self, run=False, export=False):
        if not self.ready():
            return
        self.stop()
        app = self.app
        app.stl.set(True)
        app.focus.set(False)
        try:
            end = self.point()
            points = self.via if self.via and self.via[-1] == end else [*self.via, end]
            self.rows = route_plan(app.cfg, [v.get() for v in app.values[:6]], points)
            self.duration = motion_duration(self.rows)
            self.export = export
            self.samples = trace_plan(self.rows, app.cfg, app.objects)
            self.blocked = False
            self.run = run
            self.batch()
        except ValueError as exc:
            self.info.set(str(exc))

    def batch(self):
        self.timer = None
        if not self.ready():
            return
        try:
            for _ in range(5):
                t, tip, pairs = next(self.samples)
                self.path.append(tip)
                if self.app.moments is not None:
                    pose = forward_kinematics_from_servos(sample(self.rows, t)[1], self.app.cfg.kinematics)
                    a = pose.theta1_deg
                    net = shoulder_load(self.app.moments, (a, a + pose.theta2_deg, pose.gripper_pitch_deg), self.app.cfg.springs)[1]
                    self.loads.append((t, net))
                if pairs:
                    self.blocked = True
                    self.plot()
                    segment = min(sample(self.rows, max(0, t - 1e-9))[0], len(self.rows) - 1)
                    self.info.set(
                        f"Odcinek {segment} • kontakt przy {t:.2f} s • {' / '.join(pairs[0])}. Ruch wstrzymany."
                    )
                    self.app.draw()
                    return
            self.info.set(f"Sprawdzam trasę • {len(self.path)} próbek")
            self.timer = self.app.root.after(1, self.batch)
        except StopIteration:
            self.plot()
            self.info.set(
                f"Trasa • {len(self.path)} próbek, {self.duration:.2f} s. Bez ostrzeżeń w próbkach."
            )
            self.app.draw()
            if self.export:
                try:
                    self.save()
                except OSError as exc:
                    self.info.set(f"Błąd zapisu • {exc}")
            elif self.run:
                self.last = monotonic()
                self.elapsed = 0
                self.tick()
        except (ValueError, OSError) as exc:
            self.info.set(str(exc))

    def tick(self):
        self.timer = None
        if not self.ready() or not self.app.stl.get():
            return
        now = monotonic()
        self.elapsed += min(0.1, now - self.last)
        self.last = now
        if self.loads:
            x = 12 + 286 * min(1, self.elapsed / self.duration)
            self.chart.delete("cursor")
            self.chart.create_line(x, 31, x, 114, fill="white", tags="cursor")
        self.app.program.display(sample(self.rows, self.elapsed)[1])
        if self.app.has_warning:
            self.info.set("Zatrzymano • " + self.app.warning.get())
        elif self.elapsed < self.duration:
            self.timer = self.app.root.after(25, self.tick)
        else:
            self.info.set("Cel osiągnięty w symulatorze.")

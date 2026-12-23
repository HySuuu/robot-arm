"""Edycja sceny i sekwencji bez dostępu do portu szeregowego."""

import math
from pathlib import Path
from time import monotonic
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from host.simulation.show import motion_duration, sample
from host.simulation.workbench import SHAPES, Obstacle, compile_moves, instruction, read_scene, scene_json
from host.ui.timeline import timeline


def section(app, name, title):
    frame = ttk.Frame(app.tabs, padding=12)
    app.tabs.add(frame, text=name)
    ttk.Label(frame, text=title, style="Heading.TLabel").pack(anchor="w", pady=(0, 10))
    return frame


def buttons(parent, *items):
    row = ttk.Frame(parent)
    row.pack(fill="x", pady=3)
    for name, action in items:
        ttk.Button(row, text=name, command=action, width=9).pack(side="left", expand=True, fill="x", padx=1)


def field(frame, title, initial):
    bar = ttk.Frame(frame)
    bar.pack(fill="x", pady=2)
    ttk.Label(bar, text=title).pack(side="left")
    var = tk.StringVar(value=str(initial))
    ttk.Entry(bar, textvariable=var, width=12).pack(side="right")
    return var


class ScenePanel:
    def __init__(self, app):
        self.app = app
        panel = section(app, "Scena", "Przeszkody statyczne")
        self.kind = ttk.Combobox(panel, values=SHAPES, state="readonly")
        self.kind.pack(fill="x")
        self.kind.current(0)
        self.kind.bind("<<ComboboxSelected>>", self.preset)
        self.fields = [
            field(panel, label, default)
            for label, default in zip(
                (
                    "X środka [mm]",
                    "Y środka [mm]",
                    "Z dna [mm]",
                    "Długość [mm]",
                    "Szerokość [mm]",
                    "Wysokość [mm]",
                    "Obrót Z [°]",
                ),
                (180, 0, 0, 60, 40, 50, 0),
            )
        ]
        buttons(panel, ("Dodaj", self.add), ("Zmień", lambda: self.add(True)), ("Usuń", self.remove))
        self.listbox = tk.Listbox(panel, height=7, exportselection=False)
        self.listbox.pack(fill="x", pady=5)
        self.listbox.bind("<<ListboxSelect>>", self.select)
        buttons(panel, ("Wczytaj", lambda: self.file(False)), ("Zapisz", lambda: self.file(True)))
        ttk.Label(
            panel,
            text="Widoczne w STL. Walce mają prostokątną obwiednię kolizji. Obiekty pozostają nieruchome.",
            wraplength=320,
        ).pack(anchor="w", pady=8)

    def preset(self, event):
        for v, value in zip(
            self.fields[3:6], [(60, 40, 50), (40, 40, 60), self.app.cfg.block.size][self.kind.current()]
        ):
            v.set(value)

    def select(self, event):
        if self.listbox.curselection():
            obj = self.app.objects[self.listbox.curselection()[0]]
            self.kind.set(obj.kind)
            for var, key in zip(self.fields, ("x", "y", "z", "length", "width", "height", "yaw")):
                var.set(getattr(obj, key))

    def refresh(self):
        self.listbox.delete(0, tk.END)
        for i, obj in enumerate(self.app.objects, 1):
            self.listbox.insert(tk.END, f"SC{i}   {obj.kind}   ({obj.x:g}, {obj.y:g}, {obj.z:g})")
        self.app.stl.set(True)
        self.app.draw()

    def add(self, replace=False):
        try:
            obj = Obstacle(self.kind.get(), *(float(v.get().replace(",", ".")) for v in self.fields))
            if replace:
                if not self.listbox.curselection():
                    raise ValueError("Wybierz obiekt.")
                self.app.objects[self.listbox.curselection()[0]] = obj
            elif len(self.app.objects) < 24:
                self.app.objects.append(obj)
            else:
                raise ValueError("Maksymalnie 24 obiekty.")
        except ValueError as exc:
            return messagebox.showerror("Scena", str(exc))
        self.refresh()

    def remove(self):
        for i in self.listbox.curselection():
            self.app.objects.pop(i)
        self.refresh()

    def file(self, save):
        dialog = filedialog.asksaveasfilename if save else filedialog.askopenfilename
        name = dialog(defaultextension=".json", filetypes=[("Scena", "*.json")])
        if not name:
            return
        try:
            if save:
                Path(name).write_text(scene_json(self.app.objects), encoding="utf-8")
            else:
                self.app.objects = read_scene(Path(name))
                self.refresh()
        except (ValueError, OSError, RecursionError) as exc:
            messagebox.showerror("Scena", str(exc))


class ProgramPanel:
    def __init__(self, app):
        self.app = app
        self.timer = None
        self.panel = p = section(app, "Program", "Program ruchu • offline")
        self.kind = ttk.Combobox(
            p, state="readonly", values=("Pozycja", "HOME", "Otwórz", "Zamknij", "Czekaj")
        )
        self.kind.current(0)
        self.kind.pack(fill="x")
        self.seconds = field(p, "Czas dojścia lub postoju [s]", 1.5)
        self.cycles = field(p, "Powtórzenia", 1)
        buttons(p, ("Dodaj", self.add), ("Zastąp", lambda: self.add(True)), ("Usuń", self.delete))
        self.listbox = tk.Listbox(p, height=9, exportselection=False)
        self.listbox.pack(fill="x")
        buttons(p, ("W górę", lambda: self.move(-1)), ("W dół", lambda: self.move(1)), ("Krok", self.step))
        buttons(p, ("Wczytaj", lambda: self.file(False)), ("Zapisz", lambda: self.file(True)))
        buttons(p, ("Import gestów", self.import_motion), ("Oś czasu", lambda: timeline(self)))
        self.guard = tk.BooleanVar(value=True)
        ttk.Checkbutton(p, text="Zatrzymaj przy ostrzeżeniu STL", variable=self.guard).pack(anchor="w")
        buttons(p, ("Uruchom", self.run), ("Zatrzymaj", self.stop))
        self.info = tk.StringVar(value="Pierwsza pozycja ustawia start. Lista jest wspólna z Pokazem.")
        ttk.Label(p, textvariable=self.info, wraplength=320).pack(anchor="w", pady=8)

    @property
    def rows(self):
        return self.app.show.moves

    def refresh(self, index=None):
        self.app.show.refresh()
        self.listbox.delete(0, tk.END)
        for i, row in enumerate(self.rows):
            self.listbox.insert(
                tk.END, f"{i + 1:02}   {row[0]:g}s   " + "  ".join(f"{n:.0f}°" for n in row[1:])
            )
        if index is not None and self.rows:
            index = min(index, len(self.rows) - 1)
            self.listbox.selection_set(index)
            self.listbox.see(index)

    def add(self, replace=False):
        self.stop()
        try:
            if replace and not self.listbox.curselection():
                raise ValueError("Wybierz wiersz.")
            i = self.listbox.curselection()[0] if replace else len(self.rows)
            if i >= 200:
                raise ValueError("Maksymalnie 200 pozycji.")
            if i == 0 and self.kind.get() == "Czekaj":
                raise ValueError("Najpierw ustaw pozycję startową.")
            row = instruction(
                self.kind.get(),
                float(self.seconds.get().replace(",", ".")),
                [v.get() for v in self.app.values[:6]],
                self.rows[:i],
                self.app.cfg,
            )
            self.rows[i : i + 1] = [row]
            self.refresh(i)
        except ValueError as exc:
            messagebox.showerror("Program", str(exc))

    def delete(self):
        self.stop()
        for i in self.listbox.curselection():
            self.rows.pop(i)
            self.refresh(i)

    def move(self, offset):
        self.stop()
        for i in self.listbox.curselection():
            j = i + offset
            if 0 <= j < len(self.rows):
                self.rows[i], self.rows[j] = self.rows[j], self.rows[i]
                self.refresh(j)

    def file(self, save):
        self.stop()
        self.app.show.file(save)
        self.refresh()

    def stop(self):
        if self.timer is not None:
            self.app.root.after_cancel(self.timer)
            self.timer = None
            self.info.set("Zatrzymano")

    def display(self, angles):
        for v, value in zip(self.app.values, angles):
            v.set(value)
        self.app.record()
        self.app.draw()

    def import_motion(self):
        from host.simulation.workbench import from_gestures

        self.stop()
        name = filedialog.askopenfilename(filetypes=[("Nagranie", "*.npy *.npz")])
        if not name:
            return
        try:
            rows = from_gestures(Path(name), self.app.cfg, self.app.ik.get())
        except (ValueError, OSError, EOFError) as exc:
            return messagebox.showerror("Nagranie", str(exc))
        if not self.rows or messagebox.askyesno("Nagranie", "Zastąpić bieżącą listę pozycji?"):
            self.rows[:] = rows
            self.refresh(0)
            self.info.set(f"Zaimportowano {len(rows)} pozycji")

    def step(self):
        self.stop()
        if self.rows and self.app.live.session is None:
            i = (self.listbox.curselection() or (0,))[0]
            self.display(self.rows[i][1:])
            self.refresh((i + 1) % len(self.rows))
            self.info.set(f"Podgląd pozycji {i + 1}")

    def run(self):
        self.stop()
        if self.app.live.session is not None:
            return
        try:
            self.plan = compile_moves(self.rows, int(self.cycles.get()), self.app.cfg)
        except ValueError as exc:
            return messagebox.showerror("Program", str(exc))
        self.app.stl.set(True)
        self.app.trail.clear()
        self.elapsed = 0
        self.total = motion_duration(self.plan)
        self.last = monotonic()
        self.tick()

    def tick(self):
        self.timer = None
        if self.app.live.session is not None or self.app.tabs.select() != str(self.panel):
            return
        now = monotonic()
        self.elapsed = min(self.total, self.elapsed + min(0.1, now - self.last))
        self.last = now
        done = self.elapsed >= self.total
        phase, angles = sample(self.plan, math.inf if done else self.elapsed)
        self.display(angles)
        if self.guard.get() and (self.app.has_warning or not self.app.stl.get()):
            self.info.set("Zatrzymano • " + self.app.warning.get())
            return
        self.info.set(
            f"Pozycja {min(phase + 1, len(self.plan))}/{len(self.plan)}   •   {self.elapsed:.2f} / {self.total:.2f} s"
        )
        if not done:
            self.timer = self.app.root.after(25, self.tick)

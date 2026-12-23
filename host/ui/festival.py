"""Stanowisko offline TFNiS. Brak interfejsu do wysyłania ramek serw."""

from pathlib import Path
from time import monotonic
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cv2
import numpy as np

from host.simulation.tower import Lift, feeder, route, slot
from host.ui.workbench import buttons, section
from host.vision.exhibit import detect


def available(order):
    start = len(order) // 3 * 3
    return [i for i in range(3) if start < 9 and start + i not in order]


class MatPanel:
    preview_height = 150

    def ready(self):
        return self.app.live.session is None and self.app.tabs.select() == str(self.panel)

    def picture(self, image):
        h, w = image.shape[:2]
        ratio = min(300 / w, self.preview_height / h)
        small = cv2.resize(image, (max(1, round(w * ratio)), max(1, round(h * ratio))))
        self.scale = np.array([w / small.shape[1], h / small.shape[0]])
        self.photo = tk.PhotoImage(data=cv2.imencode(".ppm", small)[1].tobytes(), format="PPM")
        self.preview.configure(image=self.photo, text="")

    def reset(self):
        self.stop()
        self.corners = []
        self.blocks = []
        self.listbox.delete(0, tk.END)
        if self.image is not None:
            self.picture(self.image)
            self.info.set("Wskaż lewy górny narożnik maty.")

    def load(self):
        if not self.ready():
            return
        self.stop()
        name = filedialog.askopenfilename(filetypes=[("Obraz", "*.png *.jpg *.jpeg *.bmp")])
        if not name:
            return
        try:
            frame = cv2.imdecode(np.fromfile(Path(name), dtype=np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                raise ValueError("Nie można odczytać obrazu.")
            self.image = frame
            self.reset()
        except (OSError, ValueError, cv2.error) as exc:
            messagebox.showerror("Zdjęcie", str(exc))

    def capture(self):
        if not self.ready():
            return
        self.stop()
        try:
            index = int(self.app.live.cam.get())
            if not 0 <= index <= 99:
                raise ValueError("Wybierz kamerę w zakładce USB.")
            cap = cv2.VideoCapture(index)
            try:
                ok, frame = cap.read()
            finally:
                cap.release()
            if not ok or frame is None:
                raise ValueError("Kamera nie dostarczyła klatki.")
            self.image = frame
            self.reset()
        except (ValueError, cv2.error) as exc:
            messagebox.showerror("Kamera", str(exc))

    def click(self, event):
        if self.image is None or len(self.corners) >= 4 or self.original is not None:
            return
        self.corners.append([event.x * self.scale[0], event.y * self.scale[1]])
        marked = self.image.copy()
        for point in self.corners:
            cv2.circle(marked, tuple(map(int, point)), max(3, round(4 * self.scale[0])), (80, 240, 100), -1)
        self.picture(marked)
        self.info.set(f"Narożniki {len(self.corners)}/4")
        if len(self.corners) == 4:
            try:
                self.analyze()
            except (ValueError, cv2.error) as exc:
                self.info.set(f"{exc} Kliknij Od nowa.")

    def analyze(self):
        self.blocks, view = detect(self.image, self.corners, size=self.app.cfg.block)
        self.picture(view)
        for i, b in enumerate(self.blocks, 1):
            self.listbox.insert(tk.END, f"{i}   X {b.x:.1f}   Y {b.y:.1f} mm   {b.yaw:.1f}°")
        self.info.set(f"Wykryto {len(self.blocks)}. Sprawdź wynik przed symulacją.")


class Festival(MatPanel):
    def __init__(self, app):
        self.app = app
        self.timer = self.original = self.image = None
        self.corners = []
        self.blocks = []
        p = self.panel = section(app, "TFNiS", "Wieża Jenga • offline")
        self.waiting = self.paused = self.interactive = False
        self.layers = tk.IntVar(value=3)
        self.tempo = tk.DoubleVar(value=1)
        options = ttk.Frame(p)
        options.pack(fill="x")
        for label, var, choices in [
            ("Warstwy", self.layers, (1, 2, 3)),
            ("Tempo ×", self.tempo, (0.5, 1, 1.5, 2)),
        ]:
            ttk.Label(options, text=label).pack(side="left", padx=4)
            ttk.Combobox(options, width=5, state="readonly", textvariable=var, values=choices).pack(
                side="left"
            )
        buttons(p, ("Automat", self.demo), ("Wybieram", self.play), ("STOP", self.stop))
        self.pause_btn = ttk.Button(p, text="Pauza", command=self.pause, state="disabled")
        self.pause_btn.pack(fill="x")
        row = ttk.Frame(p)
        row.pack(fill="x")
        self.choices = []
        for i in range(3):
            button = ttk.Button(
                row, text=f"Pole {i + 1}", state="disabled", command=lambda c=i: self.choose(c)
            )
            button.pack(side="left", expand=True, fill="x")
            self.choices.append(button)
        self.progress = ttk.Progressbar(p, maximum=9)
        self.progress.pack(fill="x", pady=3)
        self.loop = tk.BooleanVar(value=False)
        ttk.Checkbutton(p, text="Pełny ekran i pętla demonstracyjna", variable=self.loop).pack(anchor="w")
        ttk.Separator(p).pack(fill="x", pady=6)
        buttons(p, ("Zdjęcie", self.load), ("Klatka kamery", self.capture))
        ttk.Label(
            p,
            text="Mata 240 × 300 mm • kliknij narożniki od lewego górnego zgodnie z ruchem zegara.",
            wraplength=310,
        ).pack()
        self.preview = tk.Label(p, text="Brak obrazu", bg="#101923", fg="white", bd=0, highlightthickness=0)
        self.preview.pack(pady=4)
        self.preview.bind("<Button-1>", self.click)
        buttons(p, ("Od nowa", self.reset), ("Ułóż wykryte", self.detected))
        self.info = tk.StringVar(value="Demo pobiera po jednym klocku z wirtualnego podajnika.")
        ttk.Label(p, textvariable=self.info, wraplength=325).pack(pady=6)
        self.listbox = tk.Listbox(p, height=3)
        self.listbox.pack(fill="x")

    def demo(self):
        self.start([feeder(self.app.cfg.block)] * (3 * self.layers.get()), True)

    def play(self):
        self.start([feeder(self.app.cfg.block)] * (3 * self.layers.get()), True, True)

    def ask(self):
        self.waiting = True
        self.pause_btn.configure(state="disabled")
        options = available(self.order)
        for i, button in enumerate(self.choices):
            button.configure(state="normal" if i in options else "disabled")
        layer = 1 + len(self.order) // 3
        self.info.set(f"Warstwa {layer} • wybierz wolne pole 1–3. Kierunek klocków zmienia się co warstwę.")

    def choose(self, column):
        if not self.ready() or not self.waiting or column not in available(self.order):
            return
        target = 3 * (len(self.order) // 3) + column
        self.waiting = False
        for button in self.choices:
            button.configure(state="disabled")
        self.begin(self.previous, target)

    def pause(self):
        if not self.ready() or self.waiting or self.original is None:
            return
        if self.paused:
            self.paused = False
            self.pause_btn.configure(text="Pauza")
            self.last = monotonic()
            self.tick()
        elif self.timer is not None:
            self.app.root.after_cancel(self.timer)
            self.timer = None
            self.paused = True
            self.pause_btn.configure(text="Wznów")
            self.info.set("Pauza • " + self.info.get())

    def detected(self):
        if not 1 <= len(self.blocks) <= 9:
            self.info.set("Wymagane 1–9 oddzielnych klocków.")
            return
        self.start(self.blocks, False)

    def start(self, sources, demo, interactive=False):
        if not self.ready():
            return
        self.stop()
        app = self.app
        try:
            previous = None
            for i, source in enumerate(sources):
                previous = route(app.cfg, source, slot(i, app.cfg.block), previous)[-1]
        except ValueError as exc:
            self.info.set(f"Klocek {i + 1} • {exc}")
            return
        self.original = app.objects
        app.objects = []
        app.pause()
        app.stream = None
        app.stl.set(True)
        app.focus.set(False)
        app.trail.clear()
        self.sources = sources
        self.demo_mode = demo
        self.placed = []
        self.order = []
        self.previous = None
        self.progress.configure(value=0, maximum=len(sources))
        self.interactive = interactive
        self.min_margin = float("inf")
        if demo and not interactive and self.loop.get():
            app.root.attributes("-fullscreen", True)
        if interactive:
            app.draw()
            self.ask()
        else:
            self.begin(None)

    def begin(self, previous, target=None):
        i = len(self.placed)
        self.target = i if target is None else target
        try:
            self.lift = Lift(self.app.cfg, self.sources[i], slot(self.target, self.app.cfg.block), previous, self.placed.copy())
        except ValueError as exc:
            self.stop()
            self.info.set(str(exc))
            return
        self.pause_btn.configure(state="normal")
        self.app.objects = self.placed.copy()
        if not self.demo_mode:
            self.app.objects.extend(b.obstacle() for b in self.sources[i + 1 :])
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
        self.elapsed = min(self.lift.duration, self.elapsed + min(0.15, now - self.last) * self.tempo.get())
        self.last = now
        angles, app.prop = self.lift.frame(self.elapsed)
        for v, a in zip(app.values, angles):
            v.set(a)
        app.record()
        app.draw()
        if not app.stl.get():
            self.stop()
            return
        if app.has_warning:
            self.pause_btn.configure(state="disabled")
            self.info.set("Przerwano • " + app.warning.get())
            return
        i = len(self.placed)
        self.info.set(
            f"Warstwa {1 + i // 3}   •   Klocek {i + 1}/{len(self.sources)}   •   {self.elapsed:.1f} s"
        )
        self.progress.configure(value=i + self.elapsed / self.lift.duration)
        if self.elapsed >= self.lift.duration:
            self.pause_btn.configure(state="disabled")
        if self.elapsed < self.lift.duration:
            self.timer = app.root.after(25, self.tick)
        elif not self.lift.success():
            self.info.set("Próba nieudana. Sprawdź położenie klocka.")
        elif self.lift.stability(self.placed) <= 0:
            self.info.set("Przerwano • niestabilna warstwa lub nakładanie klocków")
        else:
            reserve = self.lift.stability(self.placed)
            self.min_margin = min(self.min_margin, reserve)
            self.order.append(self.target)
            self.previous = self.lift.rows[-1]
            self.placed.append(slot(self.target, self.app.cfg.block).obstacle())
            if len(self.placed) < len(self.sources):
                if self.interactive:
                    self.ask()
                else:
                    self.timer = app.root.after(150, lambda: self.begin(self.previous))
            else:
                self.info.set(f"Ułożono {len(self.placed)} • min. podparcie {self.min_margin:.1f} mm")
                if self.demo_mode and not self.interactive and self.loop.get():
                    self.timer = app.root.after(2200, self.demo)

    def stop(self):
        self.paused = self.waiting = self.interactive = False
        self.pause_btn.configure(text="Pauza", state="disabled")
        self.progress.configure(value=0)
        for button in self.choices:
            button.configure(state="disabled")
        if self.timer is not None:
            self.app.root.after_cancel(self.timer)
            self.timer = None
        if self.original is not None:
            self.app.objects = self.original
            self.original = None
            self.app.prop = None
            self.app.trail.clear()
            self.info.set("Zakończono • przywrócono scenę")
            self.app.draw()

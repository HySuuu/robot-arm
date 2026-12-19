"""Studio ramienia z symulacją offline i trybem kamery."""

from pathlib import Path
from time import monotonic
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cv2
import numpy as np

from host.assembly import assembly, draw_model
from host.config import load_config
from host.live_panel import LivePanel
from host.main import LandmarkProcessor
from host.recording import _recording
from host.scene import geometry, render
from host.show_panel import ShowPanel

DEMO = Path(__file__).resolve().parents[1] / "tests/data/przyklad_dlon.npy"


def sequence(path, cfg, ik):
    frames, times, gaps = _recording(path)
    processor = LandmarkProcessor(cfg, use_ik=ik)
    if times is None:
        times = np.arange(len(frames)) / cfg.camera.fps
    for i, frame in enumerate(frames):
        if gaps is not None and gaps[i]:
            processor.gripper.reset_candidate()
        if i and times[i] - times[i - 1] >= cfg.filter.reset_after_lost_s:
            processor.reset_tracking()
        delay = times[i + 1] - times[i] if i + 1 < len(times) else 1 / cfg.camera.fps
        yield processor.process(frame).angles, delay, i + 1, len(frames)


class Studio:
    def __init__(self, root):
        self.root = root
        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        root.configure(background="#101923")
        style.configure(
            ".",
            background="#182636",
            foreground="#ebf2fa",
            fieldbackground="#22354a",
            troughcolor="#0f1923",
            bordercolor="#31445a",
            lightcolor="#31445a",
            darkcolor="#31445a",
        )
        style.configure("TNotebook.Tab", padding=(12, 7))
        style.configure("TButton", padding=(6, 5))
        style.configure("Horizontal.TProgressbar", background="#39cf99")
        style.map("TNotebook.Tab", background=[("selected", "#185f56"), ("active", "#31445a")])
        style.map("TButton", background=[("active", "#265277")])
        style.map("TCheckbutton", background=[("active", "#24425b")])
        style.map(
            "TCombobox", fieldbackground=[("readonly", "#22354a")], foreground=[("readonly", "#ebf2fa")]
        )
        style.configure("TScale", background="#4dd8a9")
        self.cfg = load_config()
        self.path = DEMO
        self.timer = None
        self.stream = None
        self.trail = []
        self.status = tk.StringVar(value="Pozycja spoczynkowa")
        self.ik = tk.BooleanVar()
        self.loop = tk.BooleanVar(value=True)
        self.trace = tk.BooleanVar(value=True)
        self.stl = tk.BooleanVar(value=True)
        self.cloud = tk.BooleanVar(value=False)
        self.equipment = tk.BooleanVar(value=True)
        self.wires = tk.BooleanVar(value=True)
        self.focus = tk.BooleanVar(value=False)
        self.zoom = 1.0
        self.speed = tk.DoubleVar(value=1)
        self.progress = tk.DoubleVar()
        self.warning = tk.StringVar()
        root.title("Robot Arm   /   Studio")
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(side="right", fill="y", padx=8, pady=8)
        panel = ttk.Frame(self.tabs, padding=10)
        live = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(panel, text="Symulator")
        self.tabs.add(live, text="Kamera i USB")
        left = ttk.Frame(root)
        left.pack(side="left", expand=True, fill="both")
        bar = ttk.Frame(left, padding=8)
        bar.pack(fill="x")
        ttk.Checkbutton(bar, text="STL", variable=self.stl, command=self.change_mode).pack(side="left")
        ttk.Checkbutton(bar, text="Zasięg", variable=self.cloud, command=self.draw).pack(side="left")
        ttk.Button(bar, text="−", width=3, command=lambda: self.scale(0.9)).pack(side="left")
        ttk.Button(bar, text="+", width=3, command=lambda: self.scale(1.1)).pack(side="left")
        ttk.Button(bar, text="Widok domyślny", command=self.home_view).pack(side="right")
        options = ttk.Frame(left, padding=(8, 0, 8, 4))
        options.pack(fill="x")
        for text, var in [
            ("Osprzęt", self.equipment),
            ("Przewody", self.wires),
            ("Zbliżenie chwytaka", self.focus),
        ]:
            ttk.Checkbutton(options, text=text, variable=var, command=self.draw).pack(side="left", padx=4)
        self.view = tk.Label(left, bd=0, bg="#0f151e")
        self.view.pack(expand=True, fill="both")
        self.view.bind("<ButtonPress-1>", self.press)
        self.view.bind("<B1-Motion>", self.drag)
        self.view.bind("<MouseWheel>", lambda ev: self.scale(1.1 if ev.delta > 0 else 0.9))
        self.view.bind("<Button-4>", lambda _: self.scale(1.1))
        self.view.bind("<Button-5>", lambda _: self.scale(0.9))
        ttk.Label(left, textvariable=self.warning, wraplength=620, padding=6).pack(fill="x")
        self.live = LivePanel(self, live)
        self.prop = None
        self.show = ShowPanel(self)
        self.tabs.bind("<<NotebookTabChanged>>", self.tab_changed)
        ttk.Label(panel, text="Symulacja offline", font=("Arial", 13, "bold")).pack(anchor="w")
        ttk.Label(panel, textvariable=self.status).pack(anchor="w", pady=6)
        for row in [
            [("Demo", lambda: self.start(DEMO)), ("Otwórz…", self.open), ("Reset", self.reset)],
            [("Start / pauza", self.toggle), ("Krok", self.step), ("PNG", self.save)],
        ]:
            bar = ttk.Frame(panel)
            bar.pack(fill="x")
            for title, fn in row:
                ttk.Button(bar, text=title, command=fn).pack(side="left", expand=True, fill="x")
        bar = ttk.Frame(panel)
        bar.pack(fill="x", pady=8)
        for title, var, fn in [
            ("IK", self.ik, self.restart),
            ("Pętla", self.loop, None),
            ("Ślad", self.trace, self.draw),
        ]:
            ttk.Checkbutton(bar, text=title, variable=var, command=fn).pack(side="left")
        slider = ttk.Scale(panel, variable=self.progress, from_=0, to=1)
        slider.pack(fill="x")
        slider.bind("<ButtonPress-1>", lambda _: self.pause())
        slider.bind("<ButtonRelease-1>", self.seek)
        speedbar = ttk.Frame(panel)
        speedbar.pack(fill="x")
        ttk.Label(speedbar, text="Tempo").pack(side="left")
        ttk.Combobox(
            speedbar, textvariable=self.speed, values=[0.25, 0.5, 1, 1.5, 2], state="readonly", width=6
        ).pack(side="left")
        self.values = []
        self.labels = []
        controls = [(j.name, j.min_deg, j.max_deg, j.rest_deg) for j in self.cfg.joints] + [
            ("Azymut", -180, 180, -27),
            ("Elewacja", -85, 85, 22),
        ]
        for i, (name, lo, hi, value) in enumerate(controls):
            if i == 6:
                ttk.Separator(panel).pack(fill="x", pady=6)
            var = tk.DoubleVar(value=value)
            label = ttk.Label(panel)
            label.pack(anchor="w")
            self.labels.append((name, label))
            self.values.append(var)
            ttk.Scale(panel, variable=var, from_=lo, to=hi, command=lambda _, idx=i: self.slide(idx)).pack(
                fill="x", pady=(0, 5)
            )
        root.bind("<F11>", lambda _: root.attributes("-fullscreen", not root.attributes("-fullscreen")))
        root.bind("<Escape>", lambda _: root.attributes("-fullscreen", False))
        self.draw()

    def tab_changed(self, event):
        self.pause()
        self.show.stop()

    def change_mode(self):
        self.trail.clear()
        self.draw()

    def press(self, event):
        self.pointer = event.x, event.y

    def drag(self, event):
        x, y = self.pointer
        self.values[6].set((self.values[6].get() + (event.x - x) * 0.45 + 180) % 360 - 180)
        self.values[7].set(np.clip(self.values[7].get() + (event.y - y) * 0.4, -85, 85))
        self.press(event)
        self.draw()

    def scale(self, factor):
        self.zoom = np.clip(self.zoom * factor, 0.45, 3)
        self.draw()

    def home_view(self):
        self.zoom = 1
        self.focus.set(False)
        self.values[6].set(-27)
        self.values[7].set(22)
        self.draw()

    def draw(self):
        vals = [v.get() for v in self.values]
        for (name, label), v in zip(self.labels, vals):
            label.configure(text=f"{name.capitalize()}     {v:.1f}°")
        trail = self.trail if self.trace.get() else []
        if self.stl.get():
            try:
                self.image, pairs = draw_model(
                    vals[:6],
                    self.cfg,
                    *vals[6:],
                    self.zoom,
                    self.cloud.get(),
                    trail,
                    self.equipment.get(),
                    self.wires.get(),
                    self.focus.get(),
                    prop=self.prop,
                )
                self.has_warning = bool(pairs)
                self.warning.set(
                    "Możliwa kolizja • " + " · ".join(f"{a} / {b}" for a, b in pairs[:3])
                    if pairs
                    else "STL  •  Kontrola orientacyjna, bez blokady ruchu"
                )
            except (OSError, ValueError) as exc:
                self.stl.set(False)
                self.trail.clear()
                self.warning.set(str(exc))
                self.image = render(vals[:6], self.cfg, *vals[6:])
        else:
            self.warning.set("Schemat  •  Zasięg, zoom i ostrzeżenia dostępne w trybie STL")
            self.image = render(vals[:6], self.cfg, *vals[6:], trail)
        width = min(860, max(320, self.root.winfo_screenwidth() - 420))
        preview = cv2.resize(self.image, (width, round(width * 640 / 860)), interpolation=cv2.INTER_AREA)
        self.photo = tk.PhotoImage(data=cv2.imencode(".ppm", preview)[1].tobytes(), format="PPM")
        self.view.configure(image=self.photo)

    def pause(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None

    def slide(self, i):
        if i < 6:
            self.pause()
            self.stream = None
            self.status.set("Sterowanie ręczne")
            self.record()
        self.draw()

    def record(self):
        angles = [v.get() for v in self.values[:6]]
        tip = assembly(angles, self.cfg)[1] if self.stl.get() else geometry(angles, self.cfg)[0][-1]
        self.trail = (self.trail + [tip])[-180:]

    def reset(self):
        self.pause()
        self.stream = None
        self.trail.clear()
        for v, x in zip(self.values, [*self.cfg.rest_angles, -27, 22]):
            v.set(x)
        self.progress.set(0)
        self.zoom = 1
        self.focus.set(False)
        self.status.set("Pozycja spoczynkowa")
        self.draw()

    def restart(self):
        if self.stream is not None:
            play = self.timer is not None
            self.pause()
            self.stream = None
            self.tick(play)

    def start(self, path):
        self.pause()
        self.path = path
        self.stream = None
        self.tick()

    def toggle(self):
        if self.timer is None:
            self.tick()
        else:
            self.pause()

    def seek(self, event):
        fraction = min(1, max(0, event.x / max(1, event.widget.winfo_width())))
        self.pause()
        self.stream = sequence(self.path, self.cfg, self.ik.get())
        self.trail.clear()
        try:
            angles, _, _, n = next(self.stream)
            target = round(fraction * (n - 1))
            for _ in range(target):
                angles, _, _, _ = next(self.stream)
        except (ValueError, OSError, EOFError) as exc:
            self.stream = None
            messagebox.showerror("Nagranie", str(exc))
            return
        if target == n - 1:
            self.stream = None
        self.progress.set((target + 1) / n)
        self.status.set(f"{self.path.name[:22]}   {target + 1} / {n}")
        for v, x in zip(self.values, angles):
            v.set(x)
        self.record()
        self.draw()

    def step(self):
        self.pause()
        self.tick(False)

    def tick(self, play=True):
        started = monotonic()
        self.timer = None
        if self.stream is None:
            self.stream = sequence(self.path, self.cfg, self.ik.get())
            self.trail.clear()
        try:
            angles, delay, i, n = next(self.stream)
        except (ValueError, OSError, EOFError) as exc:
            self.stream = None
            messagebox.showerror("Nagranie", str(exc))
            return
        for v, x in zip(self.values, angles):
            v.set(x)
        self.progress.set(i / n)
        self.status.set(f"{self.path.name[:22]}   {i} / {n}")
        self.record()
        self.draw()
        if i == n:
            self.stream = None
            play = play and self.loop.get()
        if play:
            self.timer = self.root.after(
                max(1, round((delay / self.speed.get() - (monotonic() - started)) * 1000)), self.tick
            )

    def open(self):
        play = self.timer is not None
        self.pause()
        path = filedialog.askopenfilename(filetypes=[("Nagrania", "*.npy *.npz")])
        if path:
            self.start(Path(path))
        elif play:
            self.tick()

    def save(self):
        self.pause()
        path = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png")])
        if path:
            try:
                ok, image = cv2.imencode(".png", self.image)
                if not ok:
                    raise OSError("Nie udało się zakodować obrazu PNG.")
                Path(path).write_bytes(image.tobytes())
            except (OSError, cv2.error) as exc:
                messagebox.showerror("Zapis", str(exc))


if __name__ == "__main__":
    window = tk.Tk()
    app = Studio(window)
    window.mainloop()

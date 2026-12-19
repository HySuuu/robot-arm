"""Interaktywna prezentacja offline bez komunikacji z robotem."""

from pathlib import Path
from time import monotonic
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cv2
import numpy as np

from host.config import load_config
from host.main import LandmarkProcessor
from host.recording import _recording
from host.scene import geometry, render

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
        self.cfg = load_config()
        self.path = DEMO
        self.timer = None
        self.stream = None
        self.trail = []
        self.status = tk.StringVar(value="Pozycja spoczynkowa")
        self.ik = tk.BooleanVar()
        self.loop = tk.BooleanVar(value=True)
        self.trace = tk.BooleanVar(value=True)
        root.title("Robot Arm   /   Symulator offline")
        self.view = tk.Label(root, bd=0)
        self.view.pack(side="left")
        panel = ttk.Frame(root, padding=16)
        panel.pack(side="right", fill="y")
        ttk.Label(panel, text="SYMULACJA OFFLINE", font=("Arial", 13, "bold")).pack(anchor="w")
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
        self.values = []
        self.labels = []
        controls = [(j.name, j.min_deg, j.max_deg, j.rest_deg) for j in self.cfg.joints] + [
            ("Azymut", -180, 180, 35),
            ("Elewacja", -85, 85, 24),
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

    def draw(self):
        vals = [v.get() for v in self.values]
        for (name, label), v in zip(self.labels, vals):
            label.configure(text=f"{name.capitalize()}     {v:.1f}°")
        self.image = render(vals[:6], self.cfg, *vals[6:], self.trail if self.trace.get() else [])
        self.photo = tk.PhotoImage(data=cv2.imencode(".ppm", self.image)[1].tobytes(), format="PPM")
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
        points, _, _ = geometry([v.get() for v in self.values[:6]], self.cfg)
        self.trail = (self.trail + [points[-1]])[-180:]

    def reset(self):
        self.pause()
        self.stream = None
        self.trail.clear()
        for v, x in zip(self.values, [*self.cfg.rest_angles, 35, 24]):
            v.set(x)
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
        self.status.set(f"{self.path.name[:22]}   {i} / {n}")
        self.record()
        self.draw()
        if i == n:
            self.stream = None
            play = play and self.loop.get()
        if play:
            self.timer = self.root.after(max(1, round((delay - (monotonic() - started)) * 1000)), self.tick)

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

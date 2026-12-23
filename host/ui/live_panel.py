"""Sterowanie kamerą w Studio. Połączenie sprzętowe wymaga jawnego wyboru portu."""

from dataclasses import replace
import json
from pathlib import Path
from time import monotonic
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cv2

from host.runtime.session import Session
from host.serial_link import list_serial_ports
from host.ui.servo_panel import open_panel
from host.vision.tracking import load_operator

FILTERS = ("ema", "one_euro", "kalman")


class LivePanel:
    def __init__(self, studio, panel):
        self.app = studio
        self.session = None
        self.closing = False
        self.profile = None
        self.calibration = None
        self._last_draw = 0.0
        self._draw_cost = 0.0
        self._drawn_angles = None
        self.prefs = Path.home() / ".robot-arm-studio.json"
        self.video = tk.Label(panel, text="Kamera wyłączona", bg="#111c29", fg="white")
        self.video.pack(fill="x", pady=5)
        self.info = tk.StringVar(value="Bez połączenia USB")
        ttk.Label(panel, textvariable=self.info, justify="left", wraplength=345).pack(anchor="w")
        self.reported = tk.BooleanVar(value=False)
        ttk.Checkbutton(panel, text="Model według kątów Uno (do 1 s)", variable=self.reported).pack(anchor="w")
        self.force = ttk.Progressbar(panel, maximum=1023)
        self.force.pack(fill="x", pady=4)
        self.settings = ttk.Frame(panel)
        self.settings.pack(fill="x")
        self.cam = tk.StringVar(value=str(studio.cfg.camera.index))
        self.hand = tk.StringVar(value="auto")
        self.port = tk.StringVar()
        self.gain = tk.StringVar(value="1.0")
        self.alpha = tk.StringVar(value=str(studio.cfg.filter.ema_alpha))
        self.dead = tk.StringVar(value=str(studio.cfg.filter.deadband_deg))
        self.kind = tk.StringVar(value=studio.cfg.filter.kind)
        self.adaptive = tk.StringVar(value="1" if studio.cfg.filter.adaptive_deadband else "0")
        self.fields = {
            "filter": self.kind,
            "adaptive": self.adaptive,
            "camera": self.cam,
            "hand": self.hand,
            "gain": self.gain,
            "alpha": self.alpha,
            "dead": self.dead,
        }
        if self.prefs.is_file():
            try:
                data = json.loads(self.prefs.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    for key, var in self.fields.items():
                        if isinstance(data.get(key), str):
                            var.set(data[key])
            except (ValueError, OSError):
                self.info.set("Nie udało się odczytać ustawień.")
        for i, (title, var, options) in enumerate(
            [
                ("Kamera", self.cam, list(range(8))),
                ("Dłoń", self.hand, ["auto", "left", "right"]),
                ("Czułość XY", self.gain, [0.25, 0.5, 0.75, 1, 1.5, 2]),
                ("Port USB", self.port, []),
                ("Filtr EMA", self.alpha, [0.1, 0.2, 0.3, 0.5, 0.7, 1]),
                ("Martwa strefa °", self.dead, [0, 0.5, 1, 1.5, 2, 3]),
            ]
        ):
            ttk.Label(self.settings, text=title).grid(row=i, column=0, sticky="w")
            box = ttk.Combobox(
                self.settings,
                textvariable=var,
                values=options,
                width=17,
                state="readonly" if i == 1 else "normal",
            )
            box.grid(row=i, column=1, sticky="ew", pady=2)
            if i == 3:
                self.ports = box
        ttk.Button(self.settings, text="Odśwież", command=self.refresh).grid(row=3, column=2)
        self.profile_btn = ttk.Button(self.settings, text="Profil JSON", command=self.choose)
        self.profile_btn.grid(row=6, column=0, columnspan=2, sticky="ew")
        ttk.Button(self.settings, text="Kalibruj", command=self.calibrate).grid(row=6, column=2)
        self.corners = ttk.Frame(panel)
        for label, key in [("1. Lewy górny", "1"), ("2. Prawy dolny", "2")]:
            ttk.Button(self.corners, text=label, command=lambda k=key: self.send(k)).pack(
                side="left", expand=True, fill="x"
            )
        self.extended = tk.BooleanVar(value=False)
        ttk.Checkbutton(self.settings, text="Gesty TFNiS • tylko podgląd", variable=self.extended).grid(row=7, column=0, columnspan=3)
        ttk.Button(self.settings, text="Kalibracja serw…", command=lambda: open_panel(self)).grid(row=8,column=0,columnspan=3,sticky="ew")
        ttk.Label(self.settings, text="Wygładzanie").grid(row=9, column=0, sticky="w")
        ttk.Combobox(self.settings, textvariable=self.kind, values=list(FILTERS), width=17, state="readonly").grid(
            row=9, column=1, sticky="ew", pady=2
        )
        ttk.Checkbutton(
            self.settings, text="Martwa strefa według drżenia dłoni", variable=self.adaptive, onvalue="1", offvalue="0"
        ).grid(row=10, column=0, columnspan=3, sticky="w")
        self.start_bar = ttk.Frame(panel)
        self.start_bar.pack(fill="x", pady=5)
        for label, hardware in [("Podgląd", False), ("Połącz z Uno", True)]:
            ttk.Button(self.start_bar, text=label, command=lambda h=hardware: self.start(h)).pack(
                side="left", expand=True, fill="x"
            )
        self.stop_button = tk.Button(
            panel, text="STOP", bg="#b82537", fg="white", font=("Arial", 14, "bold"), command=self.stop
        )
        self.stop_button.pack(fill="x", pady=5)
        for row in [
            [("Wznów", "resume"), ("Precyzja", "f"), ("IK", "i")],
            [("Nagrywaj / zapisz", "r"), ("Zakończ", "quit")],
        ]:
            bar = ttk.Frame(panel)
            bar.pack(fill="x")
            for title, cmd in row:
                ttk.Button(bar, text=title, command=lambda c=cmd: self.send(c)).pack(
                    side="left", expand=True, fill="x"
                )
        bar = ttk.Frame(panel)
        bar.pack(fill="x")
        for title, action in [("Zmień profil…", self.change_profile), ("Zmień dłoń", lambda: self.send("hand"))]:
            ttk.Button(bar, text=title, command=action).pack(side="left", expand=True, fill="x")
        studio.root.bind("<space>", self.space)
        studio.root.protocol("WM_DELETE_WINDOW", self.close)

    def space(self, event):
        if self.session:
            self.stop()
            return "break"
        return None

    def refresh(self):
        try:
            self.ports["values"] = [s.split(" (")[0] for s in list_serial_ports()]
        except (ImportError, OSError) as exc:
            messagebox.showerror("USB", str(exc))

    def choose(self):
        name = filedialog.askopenfilename(filetypes=[("Profil", "*.json")])
        self.profile = Path(name) if name else None
        self.profile_btn.configure(text=self.profile.name if self.profile else "Profil JSON")

    def change_profile(self):
        """Zmiana operatora w trakcie sesji. Wymaga STOP, a ruch zaczyna dopiero „Wznów”."""
        if not self.session:
            self.choose()
            return
        sample = self.session.latest
        if not sample or not sample[4]:
            self.session.notice = "Najpierw STOP, potem zmiana operatora."
            return
        name = filedialog.askopenfilename(filetypes=[("Profil", "*.json")])
        if not name or not self.session:
            return
        try:
            operator = load_operator(Path(name))
        except (ValueError, OSError) as exc:
            messagebox.showerror("Profil", str(exc))
            return
        self.session.commands.put(operator)
        self.profile = Path(name)
        self.profile_btn.configure(text=self.profile.name)

    def calibrate(self):
        name = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Profil", "*.json")])
        if name:
            path = Path(name)
            if path.exists():
                messagebox.showerror("Kalibracja", "Podaj nową nazwę pliku.")
                return
            self.start(False, path)

    def start(self, hardware, calibration=None):
        if self.session:
            return
        try:
            cam, gain = int(self.cam.get()), float(self.gain.get())
            port = self.port.get().strip() if hardware else ""
            if cam < 0 or not 0.1 <= gain <= 2:
                raise ValueError("Kamera ≥ 0, czułość 0.1–2")
            if hardware and (not port or port.lower() == "auto"):
                raise ValueError("Wybierz konkretny port USB.")
            alpha, dead = float(self.alpha.get()), float(self.dead.get())
            if not (0 < alpha <= 1 and 0 <= dead <= 15 and self.hand.get() in ("auto", "left", "right")):
                raise ValueError("Sprawdź dłoń, EMA (0–1 bez zera) oraz martwą strefę (0–15°).")
            cfg = self.app.cfg
            if self.kind.get() not in FILTERS:
                raise ValueError("Wybierz rodzaj wygładzania.")
            cfg = replace(
                cfg,
                filter=replace(
                    cfg.filter,
                    ema_alpha=alpha,
                    deadband_deg=dead,
                    kind=self.kind.get(),
                    adaptive_deadband=self.adaptive.get() == "1",
                ),
            )
            operator = load_operator(self.profile) if self.profile and calibration is None else None
            hand = self.hand.get()
            if hand == "auto" and operator and operator.hand:
                hand = operator.hand
        except (ValueError, OSError) as exc:
            messagebox.showerror("Ustawienia", str(exc))
            return
        if hardware and not messagebox.askokcancel(
            "Rozruch Uno",
            f"Otwarcie {port} może zresetować Uno. Serwa tracą wtedy impulsy do uzbrojenia i ramię może opaść, "
            "a ze starszym firmware od razu ruszają. Podeprzyj ramię i opróżnij obszar ruchu. Kontynuować?",
        ):
            return
        try:
            self.prefs.write_text(json.dumps({k: v.get() for k, v in self.fields.items()}), encoding="utf-8")
        except OSError as exc:
            messagebox.showwarning("Ustawienia", str(exc))
        self.calibration = calibration
        if calibration:
            self.corners.pack(fill="x", before=self.stop_button)
        self.app.pause()
        self.app.stream = None
        self.app.trail.clear()
        self.app.set_live_navigation(True)
        self.settings.pack_forget()
        self.start_bar.pack_forget()
        self.info.set("Uruchamianie…")
        self._last_draw = 0.0
        self._draw_cost = 0.0
        self._drawn_angles = None
        self.session = Session()
        self.session.gestures = self.extended.get() and not hardware and calibration is None
        self.session.start(
            cfg,
            port,
            calibrate=calibration,
            cam_index=cam,
            hand=hand,
            sensitivity=gain,
            profile=operator.zone if operator else None,
            use_ik=self.app.ik.get(),
        )
        self.poll()

    def send(self, cmd):
        if self.session:
            if cmd == "quit":
                self.session.quit.set()
            else:
                if cmd == "resume":
                    sample = self.session.latest
                    if not sample or not sample[4] or sample[3] not in ("USB", "Podgląd", "Rozłączono"):
                        return
                self.session.commands.put(cmd)

    def stop(self):
        if self.session:
            self.session.stop()
            self.info.set("Żądanie STOP")

    def close(self):
        if self.session:
            self.closing = True
            self.send("quit")
        else:
            self.app.root.destroy()

    def poll(self):
        session = self.session
        while not session.waypoints.empty():
            angles = session.waypoints.get()
            if len(self.app.show.moves) < 200:
                self.app.show.moves.append([1.5, *angles])
                self.app.show.refresh()
                session.notice = f"Zapisano punkt {len(self.app.show.moves)}"
            else:
                session.notice = "Limit 200 punktów"
        if not session.thread.is_alive():
            self.session = None
            if self.closing:
                self.app.root.destroy()
                return
            self.app.set_live_navigation(False)
            self.corners.pack_forget()
            self.info.set(session.error or f"Sesja zakończona\n{session.latency or ''}".strip())
            if self.calibration and not session.error and session.saved:
                self.profile = self.calibration
                self.profile_btn.configure(text=self.profile.name)
                self.info.set("Zapisano i wybrano profil.")
            self.calibration = None
            self.video.configure(image="", text="Kamera wyłączona")
            self.force["value"] = 0
            self.settings.pack(fill="x", before=self.stop_button)
            self.start_bar.pack(fill="x", pady=5, before=self.stop_button)
            self.app.status.set("Koniec sesji")
            self.app.data.history.events.append(session.error or "Koniec sesji")
            self.app.summary.set("OFFLINE • Koniec sesji")
            self.app.data.refresh()
            return
        try:
            sample = session.latest
            if sample is None or sample is getattr(self, "shown", None):
                return
            self.shown = sample
            frame, angles, status, state, stopped, hand, fps = sample
            h, w = frame.shape[:2]
            ratio = min(348 / w, 196 / h)
            small = cv2.resize(
                frame, (round(w * ratio), round(h * ratio)), interpolation=cv2.INTER_LINEAR
            )
            self.photo = tk.PhotoImage(data=cv2.imencode(".ppm", small)[1].tobytes(), format="PPM")
            self.video.configure(image=self.photo)
            use_pos = self.reported.get() and status and monotonic() - status.timestamp < 1 and state == "USB"
            source = "POS" if use_pos else "Cel"
            target_angles = list(status.angles if use_pos else angles)
            for v, a in zip(self.app.values, target_angles):
                v.set(a)
            pos = "Brak danych POS"
            if status:
                pos = "Uno zadane  " + " ".join(map(str, status.angles)) + f"   ({monotonic() - status.timestamp:.1f} s)"
            fsr = status.fsr if status else None
            self.force["value"] = fsr or 0
            if session.notice:
                hand = session.notice
            self.info.set(
                f"{state} • {'STOP • ' if stopped else ''}{hand} • {fps:.0f} FPS • 3D {source}\n"
                + "Cel   "
                + " ".join(str(round(x)) for x in angles)
                + f"\n{pos}\nFSR  {fsr if fsr is not None else '—'} / 1023"
            )
            self.app.record()
            now = monotonic()
            moved = self._drawn_angles is None or any(
                abs(a - b) >= 0.5 for a, b in zip(target_angles, self._drawn_angles)
            )
            min_gap = max(0.10, self._draw_cost * 2.5)
            if moved and (now - self._last_draw) >= min_gap:
                t0 = monotonic()
                self.app.draw()
                self._draw_cost = min(0.5, monotonic() - t0)
                self._last_draw = monotonic()
                self._drawn_angles = target_angles
                timing = getattr(sample, "timing", None)
                if timing is not None and not use_pos:
                    timing.mark("model")
            self.app.data.history.add(angles, state, self.app.warning.get() if self.app.has_warning else "",
                                      stopped, fps, status)
            if self.app.tabs.select() == str(self.app.data.panel):
                self.app.data.refresh()
        finally:
            if self.session is session:
                self.app.root.after(40, self.poll)

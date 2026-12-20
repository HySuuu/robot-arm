"""Edycja pomiarów sześciu serw. Bez wysyłania komend do sprzętu."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from host.config import DEFAULT_CONFIG_PATH
from host.config.calibration import export


def open_panel(live):
    if live.session is not None:
        messagebox.showwarning("Serwa", "Najpierw zakończ sesję USB lub podglądu.")
        return
    app = live.app
    cfg = app.cfg
    fw = cfg.firmware
    window = tk.Toplevel(app.root)
    window.title("Kalibracja serw • offline")
    window.transient(app.root)
    window.grab_set()
    panel = ttk.Frame(window, padding=16)
    panel.pack()
    fields = []

    def field(row, col, value):
        var = tk.StringVar(window, value=str(value))
        ttk.Entry(panel, width=11, textvariable=var).grid(row=row, column=col, padx=4, pady=4)
        return var

    for i, title in enumerate(["Oś", "Spoczynek °", "Min µs", "Max µs"]):
        ttk.Label(panel, text=title).grid(row=0, column=i)
    for i, joint in enumerate(cfg.joints):
        ttk.Label(panel, text=f"{i} • {joint.name}").grid(row=i + 1, column=0, sticky="w")
        fields.append(
            [
                field(i + 1, k + 1, x)
                for k, x in enumerate((joint.rest_deg, fw.pulse_min_us[i], fw.pulse_max_us[i]))
            ]
        )
    labels = ["Kierunek ±1", "FSR próg", "FSR zwolnienie"]
    extras = []
    for i, value in enumerate((cfg.gripper.direction, fw.fsr_threshold, fw.fsr_release)):
        ttk.Label(panel, text=labels[i]).grid(row=7, column=i + 1)
        extras.append(field(8, i + 1, value))
    ttk.Label(
        panel,
        text="Wpisz sprawdzone wartości. Próg FSR 0 wyłącza blokadę.\nEksport nie zmienia aktywnej konfiguracji ani nie porusza ramieniem.",
    ).grid(row=9, column=0, columnspan=4, pady=8)

    def save():
        path = filedialog.askdirectory(
            parent=window, title="Wybierz folder nadrzędny dla nowego folderu kalibracja"
        )
        if not path:
            return
        dest = Path(path) / "kalibracja"
        try:
            rows = [(float(a.get().replace(",", ".")), int(b.get()), int(c.get())) for a, b, c in fields]
            direction, threshold, release = (int(x.get()) for x in extras)
            export(DEFAULT_CONFIG_PATH, dest, 0, direction=direction, fsr=(threshold, release), axes=rows)
        except (ValueError, OSError) as exc:
            messagebox.showerror("Nie zapisano profilu", str(exc), parent=window)
            return
        messagebox.showinfo("Profil zapisany", f"{dest}\nconfig.yaml oraz config.h", parent=window)
        window.destroy()

    ttk.Button(panel, text="Eksportuj profil…", command=save).grid(
        row=10, column=0, columnspan=4, sticky="ew"
    )
    return window

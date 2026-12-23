"""Stanowisko R2. Podgląd nie wysyła komend."""

from time import monotonic
import tkinter as tk
from tkinter import ttk

import cv2

from host.ik import forward_kinematics_from_servos
from host.simulation.assembly import draw_model
from host.simulation.loads import budget, shoulder_load, springs
from host.ui.servo_panel import open_panel


def telemetry(sample, targets, now):
    if sample is None:
        return "Bez danych USB", targets, None
    _, goal, status, state, stopped, _, _ = sample
    mode = state + (" • STOP" if stopped else "")
    if state == "USB" and status and 0 <= now - status.timestamp < 1:
        return mode, goal, status
    return mode + " • brak aktualnego POS", goal, None


def load_text(angles, cfg, moments):
    pose = forward_kinematics_from_servos(angles, cfg.kinematics)
    a = pose.theta1_deg
    raw, net = shoulder_load(moments, (a, a + pose.theta2_deg, pose.gripper_pitch_deg), cfg.springs)
    length, torque = springs(a, cfg.springs)
    return (
        f"Bark     {raw:+.2f} bez sprężyn    /    {net:+.2f} z parą    kgf·cm\n"
        f"Sprężyny     {length:.1f} mm    /    moment pary {torque:+.2f} kgf·cm"
    )


STEPS = [
    (
        "Mechanika",
        "Przy odłączonym zasilaniu podeprzyj ramię. Sprawdź mocowanie, prowadzenie przewodów, zaczepy i blokadę narzędzia.",
    ),
    (
        "Geometria",
        "Porównaj rozstaw osi 200 i 180 mm z wydrukiem. Dla Jengi sprawdź wymiar 178,85 mm od osi nadgarstka do końca szczęk.",
    ),
    (
        "Serwa",
        "Przygotuj zmierzone pozycje spoczynkowe oraz granice impulsów wszystkich sześciu serw. Nie przenoś zakresu Jengi na chwytak adaptacyjny.",
    ),
    (
        "FSR i eksport",
        "Sprawdź odczyty czujnika bez nacisku i z obciążeniem. Próg zwolnienia powinien być niższy od progu zatrzymania. Wyeksportuj profil Jengi w edytorze.",
    ),
    (
        "Odbiór",
        "Porównaj zapisane config.yaml i config.h. Eksport nie aktywuje ustawień. Przed ruchem potwierdź STOP, zasilanie i ograniczenia mechaniczne. Nie odtwarzaj starych tras.",
    ),
]


def open_r2(app):
    old = getattr(app, "r2", None)
    if old and old.winfo_exists():
        old.lift()
        return old
    win = app.r2 = tk.Toplevel(app.root)
    win.title("Robot Arm   /   R2")
    tabs = ttk.Notebook(win)
    tabs.pack(fill="both", expand=True, padx=10, pady=10)
    model, wizard, diag = [ttk.Frame(tabs, padding=10) for _ in range(3)]
    for tab, name in zip((model, wizard, diag), ("Chwytaki 3D", "Pierwsze uruchomienie", "Diagnostyka")):
        tabs.add(tab, text=name)

    bar = ttk.Frame(model)
    bar.pack(fill="x")
    adaptive = tk.BooleanVar(win, False)
    angle = tk.DoubleVar(win, 0)
    close = tk.BooleanVar(win, True)
    view = ttk.Label(model)
    info = ttk.Label(model)
    last = None

    def render():
        nonlocal last
        selected = adaptive.get()
        slider.configure(state="normal" if selected else "disabled")
        vals = [v.get() for v in app.values]
        key = (*vals, selected, angle.get(), close.get())
        if key == last:
            return
        img, _ = draw_model(
            vals[:6], app.cfg, *vals[6:], focus=close.get(), finger_deg=angle.get() if selected else None
        )
        view.photo = tk.PhotoImage(
            master=win, data=cv2.imencode(".ppm", cv2.resize(img, (580, 432)))[1].tobytes(), format="PPM"
        )
        view.configure(image=view.photo)
        info.configure(
            text=(
                f"Palce {angle.get():.1f}° • stopki równoległe • symulacja bez USB"
                if selected
                else "Jenga • rozwarcie według osi 5 w Studio"
            )
        )
        last = key

    for name, value in (("Jenga", False), ("Adaptacyjny", True)):
        ttk.Radiobutton(bar, text=name, value=value, variable=adaptive, command=render).pack(
            side="left", padx=5
        )
    ttk.Checkbutton(bar, text="Zbliżenie", variable=close, command=render).pack(side="right")
    slider = ttk.Scale(model, variable=angle, from_=0, to=22)
    slider.pack(fill="x", pady=4)
    info.pack()
    view.pack()
    ttk.Label(model, text="Osie i widok ze Studio • osobny podgląd offline • bez zmiany sterowania").pack()

    index = 0
    title = ttk.Label(wizard, style="Heading.TLabel")
    title.pack(anchor="w", pady=12)
    text = ttk.Label(wizard, wraplength=500, justify="left")
    text.pack(anchor="w", pady=10)
    editor = ttk.Button(wizard, text="Edytor serw i FSR • eksport", command=lambda: open_panel(app.live))
    editor.pack(anchor="w", pady=12)
    checked = tk.BooleanVar(win)
    bottom = ttk.Frame(wizard)
    bottom.pack(side="bottom", fill="x")

    def navigate(change):
        nonlocal index
        index = max(0, min(len(STEPS) - 1, index + change))
        name, description = STEPS[index]
        title.configure(text=f"{index + 1} / {len(STEPS)}    {name}")
        text.configure(text=description)
        back.configure(state="normal" if index else "disabled")
        editor.configure(state="normal" if index in (2, 3) else "disabled")
        checked.set(False)
        advance.configure(state="disabled", text="Dalej" if index < 4 else "Zamknij")

    ttk.Checkbutton(
        wizard,
        text="Sprawdziłem ten krok",
        variable=checked,
        command=lambda: advance.configure(state="normal" if checked.get() else "disabled"),
    ).pack(anchor="w")
    back = ttk.Button(bottom, text="Wstecz", command=lambda: navigate(-1))
    advance = ttk.Button(bottom, command=lambda: navigate(1) if index < 4 else win.destroy())
    back.pack(side="left")
    advance.pack(side="right")
    navigate(0)

    state = ttk.Label(diag, style="Heading.TLabel")
    state.pack(anchor="w")
    table = ttk.Treeview(diag, columns=("axis", "goal", "pos", "diff", "range"), show="headings", height=6)
    for col, label in zip(table["columns"], ("Oś", "Cel °", "Zadane Uno °", "Zadane − cel °", "Zakres °")):
        table.heading(col, text=label)
        table.column(col, width=110, anchor="center")
    for i in range(6):
        table.insert("", "end", iid=str(i))
    table.pack(pady=12)
    sensor = ttk.Label(diag)
    sensor.pack(anchor="w")
    gauge = ttk.Progressbar(diag, maximum=1023)
    gauge.pack(fill="x", pady=6)
    load = ttk.Label(diag)
    load.pack(anchor="w", pady=10)
    ttk.Label(
        diag,
        wraplength=530,
        text="Zadane Uno to kąty wysłane do serw. Brak pomiaru fizycznej pozycji i momentu. Statyka dla Jengi z klockiem 18 g, masa z ustawień druku. FSR w jednostkach ADC.",
    ).pack(anchor="w")
    moments = budget()[1]

    def poll():
        if tabs.index("current") == 0:
            render()
        elif tabs.index("current") == 2:
            session = app.live.session
            sample = session.latest if session else None
            mode, targets, status = telemetry(sample, [v.get() for v in app.values[:6]], monotonic())
            state.configure(text=mode)
            for i, j in enumerate(app.cfg.joints):
                pos = status.angles[i] if status else None
                table.item(
                    str(i),
                    values=(
                        j.name,
                        f"{targets[i]:.1f}",
                        "—" if pos is None else f"{pos:.1f}",
                        "—" if pos is None else f"{pos - targets[i]:+.1f}",
                        f"{j.min_deg:g}–{j.max_deg:g}",
                    ),
                )
            fsr = status.fsr if status else None
            fw = app.cfg.firmware
            gauge.configure(value=fsr or 0)
            sensor.configure(
                text=f"FSR   {fsr if fsr is not None else '—'} / 1023     •     próg {fw.fsr_threshold}     •     zwolnienie {fw.fsr_release}"
            )
            load.configure(text=load_text(status.angles if status else targets, app.cfg, moments))
        win.refresh_id = win.after(180, poll)

    poll()
    win.bind("<Destroy>", lambda event: win.after_cancel(win.refresh_id) if event.widget is win else None)
    return win

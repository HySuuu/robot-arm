"""Edycja klatek i nauka pozycji wyłącznie w symulatorze."""

from bisect import bisect_left
from itertools import accumulate
import tkinter as tk
from tkinter import messagebox, ttk

from host.simulation.show import plan, sample, validate


def key_times(rows, cfg):
    if len(rows) < 2:
        return rows, [0.0] if rows else []
    moves = plan(rows, cfg)
    return moves, list(accumulate((r[0] for r in moves[1:]), initial=0.0))


def edit(rows, index, row, insert, cfg):
    result = list(rows)
    if not 0 <= index <= len(rows) or (not insert and index == len(rows)):
        raise ValueError("Wybierz pozycję.")
    result[index : index + (0 if insert else 1)] = [row.copy()]
    validate(result if len(result) > 1 else result * 2, cfg)
    return result


def teach(app):
    if app.live.session is not None or app.tabs.index("current") != 0:
        return
    app.pause()
    app.program.stop()
    try:
        row = [float(app.program.seconds.get().replace(",", ".")), *[v.get() for v in app.values[:6]]]
        rows = app.program.rows
        rows[:] = edit(rows, len(rows), row, True, app.cfg)
        app.program.refresh(len(rows) - 1)
        app.status.set(f"Zapamiętano pozycję {len(rows)} • Program")
    except ValueError as exc:
        messagebox.showerror("Nauka", str(exc))


def timeline(panel):
    app = panel.app
    if app.live.session is not None or app.tabs.select() != str(panel.panel):
        return
    panel.stop()
    win = tk.Toplevel(app.root)
    win.title("Program • oś czasu i nauka pozycji")
    win.transient(app.root)
    win.grab_set()
    frame = ttk.Frame(win, padding=12)
    frame.pack()
    rows = [r.copy() for r in panel.rows]
    undo = []
    selected = 0
    canvas = tk.Canvas(frame, width=660, height=235, bg="#101923", highlightthickness=0)
    canvas.pack()
    label = ttk.Label(frame)
    label.pack(anchor="w", pady=6)
    controls = ttk.Frame(frame)
    controls.pack(fill="x")
    fields = []
    colors = ("#63dcfc", "#f2bf57", "#86e68c", "#e8a4ff", "#ff947c", "#e2e8ef")
    for i, name in enumerate(["Czas [s]", *[j.name for j in app.cfg.joints]]):
        ttk.Label(controls, text=name).grid(row=0, column=i)
        v = tk.StringVar(win)
        fields.append(v)
        ttk.Entry(controls, width=11, textvariable=v).grid(row=1, column=i, padx=2)
    original = [v.get() for v in app.values[:6]]

    def redraw(index):
        nonlocal selected, moves, times
        selected = min(max(index, 0), max(0, len(rows) - 1))
        moves, times = key_times(rows, app.cfg)
        canvas.delete("all")
        total = times[-1] if times else 0
        xs = [100 + 545 * t / (total or 1) for t in times]
        if xs:
            canvas.create_line(xs[selected], 4, xs[selected], 210, fill="white", dash=(3, 3))
        for i, joint in enumerate(app.cfg.joints):
            y = 33 + i * 35
            canvas.create_text(8, y - 13, anchor="w", fill=colors[i], text=joint.name)
            canvas.create_line(100, y, 645, y, fill="#344b60")
            points = [
                (x, y - 25 * (r[i + 1] - joint.min_deg) / (joint.max_deg - joint.min_deg))
                for x, r in zip(xs, rows)
            ]
            if len(points) > 1:
                canvas.create_line(*points, fill=colors[i], width=2)
            for x, h in points:
                canvas.create_oval(x - 3, h - 3, x + 3, h + 3, fill=colors[i])
        canvas.create_text(100, 222, anchor="w", fill="white", text="Start")
        canvas.create_text(645, 222, anchor="e", fill="white", text=f"{total:.2f} s")
        row = rows[selected] if rows else [1.5, *original]
        for v, a in zip(fields, row):
            v.set(str(a))
        label.configure(
            text=f"Klatka {selected + 1 if rows else 0}/{len(rows)}    •    Kliknij wykres, aby wybrać. Przeciągnij, aby przewinąć."
        )
        panel.display(row[1:])

    def seek(event, preview=False):
        if not rows:
            return
        t = min(1, max(0, (event.x - 100) / 545)) * times[-1]
        if preview:
            panel.display(sample(moves, t)[1])
            canvas.delete("cursor")
            canvas.create_line(event.x, 0, event.x, 210, fill="#ffcc55", tags="cursor")
        else:
            i = bisect_left(times, t)
            if i and t - times[i - 1] < times[i] - t:
                i -= 1
            redraw(i)

    def update(action):
        if action == "undo":
            if undo:
                prior, index = undo.pop()
                rows[:] = prior
                redraw(index)
            return
        try:
            row = [float(v.get().replace(",", ".")) for v in fields]
            insert = action == "insert"
            index = selected + int(insert and bool(rows))
            changed = (
                edit(rows, index, row, insert, app.cfg)
                if action != "preview"
                else edit([], 0, row, True, app.cfg)
            )
            if action == "preview":
                panel.display(row[1:])
                return
            undo.append((rows.copy(), selected))
            rows[:] = changed
            redraw(index)
        except ValueError as exc:
            messagebox.showerror("Pozycja", str(exc), parent=win)

    def close(save):
        if save:
            panel.rows[:] = rows
            panel.refresh(selected)
        panel.display(rows[selected][1:] if save and rows else original)
        win.destroy()

    win.bind("<Prior>", lambda _: redraw(selected - 1))
    win.bind("<Next>", lambda _: redraw(selected + 1))
    canvas.bind("<B1-Motion>", lambda e: seek(e, True))
    canvas.bind("<ButtonRelease-1>", seek)
    actions = ttk.Frame(frame)
    actions.pack(fill="x", pady=10)
    for name, key in [
        ("Podgląd", "preview"),
        ("Wstaw po", "insert"),
        ("Zastąp", "replace"),
        ("Cofnij", "undo"),
    ]:
        ttk.Button(actions, text=name, command=lambda k=key: update(k)).pack(side="left")
    for name, save in [("Zastosuj", True), ("Anuluj", False)]:
        ttk.Button(actions, text=name, command=lambda s=save: close(s)).pack(side="right")
    win.protocol("WM_DELETE_WINDOW", lambda: close(False))
    moves, times = [], []
    redraw((panel.listbox.curselection() or (0,))[0])
    return win

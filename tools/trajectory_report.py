"""Porównanie profili ruchu: czas, odchyłka TCP, limity osi i momenty. Nie łączy się z Uno.

python -m tools.trajectory_report raport

Wykresy wymagają matplotlib, a porównanie momentów z PyBullet Pythona 3.11 i pakietu pybullet.
"""

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from host.config import load_config
from host.simulation.inertia import bodies
from studio3.dynamics import NAMES, UNIT, assess
from studio3.laws import LAWS, joint_law
from studio3.paths import STEP, Arc, Motion, deviation, move, polyline, tips, trace
from studio3.planner import Planner, curve, schedule
from studio3.rigid import inverse_dynamics
from studio3.trajectory import limits
from tools.dynamics_report import bullet, motion
from tools.spring_report import BLUE, GRAY, INK, ORANGE, axes, write

PAYLOAD = 18.0  # g
CORNER = 5.0  # mm
A, B, OVER = (235.0, -85.0, 40.0), (235.0, 85.0, 40.0), (275.0, 0.0, 42.0)
LIFT = (A, (235.0, -85.0, 90.0), (235.0, 85.0, 90.0), B)
PRESENT = "między punktami trasy"


def routes():
    """Nazwa, odcinki, tolerancja naroża."""
    yield "Linia 170 mm", polyline([A, B]), 0.0
    yield "Łuk przez trzy punkty", [Arc(A, B, OVER)], 0.0
    yield "Podniesienie i przeniesienie, postój w narożach", polyline(LIFT), 0.0
    yield f"Podniesienie i przeniesienie, naroża do {CORNER:g} mm", polyline(LIFT), CORNER


@dataclass
class Result:
    route: str
    law: str
    motion: Motion
    moments: np.ndarray  # największe momenty osi 0–3, ze sprężynami [kgf·cm]
    gap: float | None  # różnica względem PyBullet [kgf·cm]


def present(p, pieces, corner):
    """Dotychczasowy przejazd planera, przeliczony na równe odstępy."""
    if len(pieces) > 1:
        return None
    kind = "arc" if isinstance(pieces[0], Arc) else "line"
    found = schedule(p, p.path(curve(A, B, OVER, kind)))
    clock = np.r_[0, np.cumsum([dt for _, _, dt in found.samples])][:-1]
    rows = np.array([q for _, q, _ in found.samples])
    count = max(1, round(clock[-1] / STEP))
    times = np.linspace(0, clock[-1], count + 1)
    q = np.column_stack([np.interp(times, clock, column) for column in rows.T])
    middle = tips((rows[:-1] + rows[1:]) / 2, p.cfg)
    error = float(deviation(np.concatenate([found.xyz, middle]), trace(pieces[0])).max())
    return Motion(q, clock[-1] / count, PRESENT, error, 0.0, tips(q, p.cfg), p.cfg)


def results(cfg):
    p = Planner(cfg)
    parts = bodies(cfg)
    for name, pieces, corner in routes():
        moves = [present(p, pieces, corner)]
        moves += [move(pieces, p.ik, cfg, law=law, corner=corner) for law in LAWS]
        for item in filter(None, moves):
            study = assess(cfg, item.q, np.full(len(item.q), item.dt), PAYLOAD, model="bryły")
            state = motion(cfg, item.q, item.dt)
            load = np.full(len(item.q), PAYLOAD * 1e-3)
            other = bullet(cfg, *state, parts, load)
            gap = (
                None
                if other is None
                else float(np.abs(inverse_dynamics(cfg, *state, parts, load) - other).max() / UNIT)
            )
            yield Result(name, item.law, item, np.abs(study.series()[1]).max(0), gap)


def synchronized(cfg, delta=(60.0, 30.0, -20.0, 10.0, 0.0, 0.0)):
    """Czas ruchu osi osobno i razem, dla obu profili."""
    bounds = limits(cfg)
    for law in LAWS:
        alone = [joint_law(np.eye(6)[i] * d, bounds, law)[0].duration for i, d in enumerate(delta)]
        yield law, alone, *joint_law(delta, bounds, law)


def plots(folder, cfg, found):
    from matplotlib.figure import Figure

    colors = dict(zip(LAWS, (BLUE, ORANGE)))
    figure = Figure(figsize=(7.5, 7.5), dpi=150, layout="constrained")
    rows = figure.subplots(3, 1, sharex=True)
    bounds = [float(b[0]) for b in limits(cfg)]
    for law, color in colors.items():
        profile = joint_law([60, 0, 0, 0, 0, 0], limits(cfg), law)[0]
        t = np.linspace(0, profile.duration, 4001)
        values = 60 * profile(t)
        for ax in rows:
            t, values = (t[1:] + t[:-1]) / 2, np.diff(values) / np.diff(t)
            ax.plot(t[2:-2], values[2:-2], color=color, linewidth=2, label=LAWS[law])
    for ax, title, bound in zip(
        rows, ("Prędkość [°/s]", "Przyspieszenie [°/s²]", "Szarpnięcie [°/s³]"), bounds
    ):
        ax.set_title(title, loc="left", fontsize=11, color=INK)
        for value in (bound, -bound)[: 1 if ax is rows[0] else 2]:
            ax.axhline(value, color=GRAY, linewidth=1, linestyle="--")
        ax.grid(color="#e4e3df", linewidth=0.6)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
    figure.legend(*rows[0].get_legend_handles_labels(), loc="outside upper left", ncols=2, frameon=False)
    rows[-1].set_xlabel("Czas [s], obrót podstawy o 60°, linia przerywana to limit")
    figure.savefig(folder / "profile.png")

    figure, ax = axes("Naroża trasy podniesienia, widok z przodu", "Y [mm]", "Z [mm]")
    path = np.array(LIFT)
    ax.axhline(0, color="white", linewidth=0)
    ax.plot(path[:, 1], path[:, 2], color=GRAY, linewidth=1.5, linestyle="--", label="zadane odcinki")
    for item in found:
        if "naroża do" in item.route:
            xyz = item.motion.xyz
            ax.plot(
                xyz[:, 1],
                xyz[:, 2],
                color=colors[item.law],
                linewidth=2,
                marker="o",
                markersize=3,
                label=LAWS[item.law],
            )
    ax.set(xlim=(-92, 92), ylim=(36, 97))
    ax.legend(frameon=False, loc="lower center")
    figure.savefig(folder / "naroza.png")
    return ["profile.png", "naroza.png"]


def report(folder, draw_plots=True):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    found = list(results(cfg))
    lines = [
        "# Raport trajektorii",
        "",
        "Wynik modelu, bez pomiaru na robocie. Czas zależy od limitów prędkości i rampy z konfiguracji.",
        "",
        "| Trasa | Profil | Czas | Odchyłka TCP | Przy narożu | Prędkość | Przyspieszenie | Szarpnięcie |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in found:
        s = item.motion.summary()
        lines.append(
            f"| {item.route} | {LAWS.get(item.law, item.law)} | {s['czas_s']:.2f} s | {s['blad_toru_mm']:.2f} mm "
            f"| {s['naroze_mm']:.2f} mm | {s['predkosc_proc']:.0f}% | {s['przyspieszenie_proc']:.0f}% | {s['szarpniecie_proc']:.0f}% |"
        )
    lines += [
        "",
        "Procenty oznaczają wykorzystanie limitu najbardziej obciążonej osi. Szarpnięcie liczone jest z próbek, "
        f"a dotychczasowy przejazd przeliczono na odstęp około {STEP:g} s.",
        "",
        "## Momenty",
        "",
        f"Największe wartości w kgf·cm, pełne bryły, sprężyny i ładunek {PAYLOAD:g} g.",
        "",
        "| Trasa | Profil | " + " | ".join(NAMES) + " |",
        "| --- | --- |" + " ---: |" * len(NAMES),
    ]
    for item in found:
        lines.append(
            f"| {item.route} | {LAWS.get(item.law, item.law)} | "
            + " | ".join(f"{v:.2f}" for v in item.moments)
            + " |"
        )
    gaps = [item.gap for item in found if item.gap is not None]
    lines += [
        "",
        f"Największa różnica względem PyBullet, osie 0–4 bez sprężyn: {max(gaps):.1e} kgf·cm."
        if gaps
        else "PyBullet nie był dostępny.",
    ]
    lines += [
        "",
        "## Synchronizacja osi",
        "",
        "Podstawa 60°, bark 30°, łokieć −20°, nadgarstek 10°. Wszystkie osie kończą razem z najwolniejszą.",
        "",
        "| Profil | " + " | ".join(f"{n} osobno" for n in NAMES) + " | Wspólny czas |",
        "| --- |" + " ---: |" * (len(NAMES) + 1),
    ]
    for law, alone, profile, _ in synchronized(cfg):
        lines.append(
            f"| {LAWS[law]} | "
            + " | ".join(f"{t:.2f} s" for t in alone[:4])
            + f" | {profile.duration:.2f} s |"
        )
    write(
        folder / "trajektorie.csv",
        [
            "trasa",
            "profil",
            "t_s",
            *[f"os{i}_deg" for i in range(1, 7)],
            "x_mm",
            "y_mm",
            "z_mm",
            *[f"szarpniecie{i}_deg_s3" for i in range(1, 7)],
        ],
        [
            [r.route, r.law, float(t), *map(float, q), *map(float, xyz), *map(float, jerk)]
            for r in found
            for t, q, xyz, jerk in zip(r.motion.times, r.motion.q, r.motion.xyz, r.motion.jerk)
        ],
    )
    saved = []
    if draw_plots:
        try:
            saved = plots(folder, cfg, found)
        except ImportError:
            print("Bez wykresów. Zainstaluj matplotlib: python -m pip install matplotlib")
    lines += [
        "",
        *[f"![{name}]({name})" for name in saved],
        "",
        "Plik trajektorie.csv: separator to średnik, znak dziesiętny to kropka.",
    ]
    (folder / "raport.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args(argv)
    try:
        report(args.folder)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Zapisano {args.folder / 'raport.md'}")


if __name__ == "__main__":
    main()

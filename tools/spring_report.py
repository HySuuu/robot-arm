"""Raport kompensacji barku: moment pary, wspólne trajektorie i niepewność. Nie łączy się z Uno.

python -m tools.spring_report raport
python -m tools.spring_report raport --pomiar sprezyny.json

Bez pliku pomiaru wynik opisuje założenia modelu, a nie zbudowane ramię.
"""

import argparse
import csv
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from host.config import load_config
from host.config.models import SpringsConfig
from host.ik import forward_kinematics_from_servos
from host.simulation.loads import budget, shoulder_load
from host.simulation.show import sample
from host.simulation.springs import (
    NCM,
    dead_centre,
    hooks,
    moment,
    pair_moment,
    pull,
    tension,
    turning,
    turning_angle,
    twist,
)
from studio3.balance import Settings, analyze
from studio3.stops import phases
from tools.measure_springs import error, load

STEP = 0.04
PAYLOAD = 18
ANGLES = np.arange(15, 151)
# Założone odchyłki, rozkład jednostajny. To nie są dane producenta ani pomiar.
FORCE, RATE, FREE, HOOK = 0.10, 0.10, 1.0, 1.0  # udział, udział, mm, mm
CALIPER = 0.5  # mm, odchyłka zaczepu zmierzonego suwmiarką


def trajectories(cfg):
    """Te same próbki kątów dla każdego wariantu: (nazwa, czasy, kąty serw)."""
    motions = {tuple(map(tuple, p.rows)): p for p in phases(cfg)}
    for rows, phase in motions.items():
        name = "Klocek na wieżę" if phase.placed else "Daleki zasięg 270 mm"
        times = np.arange(0, sum(r[0] for r in rows[1:]) + STEP / 2, STEP)
        yield name, times, np.array([sample(rows, t)[1] for t in times])
    sweep = np.array([[90, a, 110, 90, 90, 90] for a in ANGLES], float)
    yield "Przegląd barku 15–150°", np.arange(len(sweep)) * STEP, sweep


def pitches(q, cfg):
    p = forward_kinematics_from_servos(q, cfg.kinematics)
    return p.theta1_deg, p.theta1_deg + p.theta2_deg, p.gripper_pitch_deg


def bullet(cfg, poses):
    """Moment grawitacji barku z PyBullet [kgf·cm] albo None bez tego pakietu."""
    try:
        import pybullet  # noqa: F401
    except ImportError:
        return None
    from studio3.physics import UNIT, chain, link_data, world

    k = cfg.kinematics
    lengths = np.array([k.l1_mm, k.l2_mm, k.l_tool_mm]) * 0.001
    links = list(link_data(budget(masses={"klocek": PAYLOAD})[0], lengths, cfg))
    result = []
    with world() as b:
        robot = chain(b, links, lengths)
        for q in poses:
            p = forward_kinematics_from_servos(q, k)
            angles = np.radians([p.theta1_deg, p.theta2_deg, p.theta3_deg]).tolist()
            result.append(b.calculateInverseDynamics(robot, angles, [0] * 3, [0] * 3)[0] / UNIT)
    return np.array(result)


@dataclass
class Comparison:
    name: str
    times: np.ndarray
    q: np.ndarray
    gravity: np.ndarray
    net: dict  # wariant sprężyn: moment serwa barku [kgf·cm]
    difference: dict  # model: największa różnica względem R2 [kgf·cm]

    def summary(self):
        raw = np.abs(self.gravity)
        for name, values in {"bez sprężyn": self.gravity, **self.net}.items():
            loaded = np.abs(values)
            yield name, loaded.max(), float(np.sqrt(np.mean(values**2))), 100 * np.mean(loaded > raw + 1e-9)


def compare(cfg, variants):
    """Moment barku bez ruchu na wspólnych próbkach, liczony trzema modelami."""
    moments = budget(masses={"klocek": PAYLOAD})[1]
    for name, times, q in trajectories(cfg):
        angles = [pitches(row, cfg) for row in q]
        gravity = np.array([shoulder_load(moments, a)[0] for a in angles])
        net = {
            label: np.array([shoulder_load(moments, a, pair)[1] for a in angles])
            for label, pair in variants.items()
        }
        first = next(iter(variants))
        setup = replace(cfg, springs=variants[first])
        spatial = [analyze(setup, row, Settings(payload=PAYLOAD))["torque_kgf_cm"][0] for row in q]
        difference = {"statyka 3D": float(np.abs(net[first] - spatial).max())}
        simulated = bullet(cfg, q)
        if simulated is not None:
            difference["PyBullet"] = float(np.abs(gravity - simulated).max())
        yield Comparison(name, times, q, gravity, net, difference)


def draw(rng, count, spring, covariance=None):
    """Losowe sprężyny. Z pomiaru: kowariancja dopasowania. Bez pomiaru: założone odchyłki."""
    if covariance is None:
        free = spring.free_mm + rng.uniform(-FREE, FREE, count)
        force = spring.force_n * (1 + rng.uniform(-FORCE, FORCE, count))
        rate = spring.rate_n_mm * (1 + rng.uniform(-RATE, RATE, count))
        hook = HOOK
    else:
        free = np.full(count, spring.free_mm)
        force, rate = rng.multivariate_normal((spring.force_n, spring.rate_n_mm), covariance, count).T
        hook = CALIPER
    arm = spring.arm_mm + rng.uniform(-hook, hook, (count, 2))
    bracket = spring.bracket_mm + rng.uniform(-hook, hook, (count, 2))
    return free, force, rate, arm, bracket


def torque(degrees, free, force, rate, arm, bracket):
    point, line = hooks(degrees, arm, bracket)
    length = np.hypot(line[..., 0], line[..., 1])
    lever = (point[..., 0] * line[..., 1] - point[..., 1] * line[..., 0]) / length
    return lever * tension(length, free, force, rate) / NCM


@dataclass
class Spread:
    low: np.ndarray
    middle: np.ndarray
    high: np.ndarray
    turn: np.ndarray
    share: dict  # źródło: rozrzut momentu p5–p95 przy 15° [kgf·cm]


def uncertainty(pair, fits=None, count=20000, seed=0):
    """Monte Carlo: rozrzut momentu pary i kąta zmiany znaku."""
    if not 100 <= count <= 1_000_000:
        raise ValueError("Liczba losowań 100–1000000")
    rng = np.random.default_rng(seed)
    a, b = (
        draw(rng, count, spring, fits and fits[side]["covariance"])
        for side, spring in (("a", pair.a), ("b", pair.b))
    )

    def total(angle):
        return torque(angle, *a) + torque(angle, *b)

    bands = np.array([np.percentile(total(angle), (5, 50, 95)) for angle in ANGLES.astype(float)])
    turn = turning(total, dead_centre(*a[3:]), dead_centre(*b[3:]))
    # Udział źródeł: zmienia się tylko jedna grupa, reszta ma wartości środkowe.
    centre = [
        (s.free_mm, s.force_n, s.rate_n_mm, np.array(s.arm_mm), np.array(s.bracket_mm))
        for s in (pair.a, pair.b)
    ]
    share = {}
    for name, picked in (("siła i sztywność", (0, 1, 2)), ("zaczepy", (3, 4))):
        mixed = [
            [(drawn if i in picked else fixed)[i] for i in range(5)] for drawn, fixed in zip((a, b), centre)
        ]
        values = torque(15.0, *mixed[0]) + torque(15.0, *mixed[1])
        share[name] = float(np.ptp(np.percentile(values, (5, 95))))
    return Spread(*bands.T, np.percentile(turn, (5, 50, 95)), share)


def write(path, header, rows):
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(header)
        writer.writerows([f"{v:.5g}" if isinstance(v, float) else v for v in row] for row in rows)


BLUE, ORANGE, GRAY, INK = "#257de0", "#f47230", "#898781", "#0b0b0b"


def axes(title, across, up, size=(7.5, 4.2)):
    from matplotlib.figure import Figure

    figure = Figure(figsize=size, dpi=150, layout="constrained")
    ax = figure.subplots()
    ax.set_title(title, loc="left", fontsize=11, color=INK)
    ax.set(xlabel=across, ylabel=up)
    ax.axhline(0, color=GRAY, linewidth=0.8)
    ax.grid(color="#e4e3df", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    return figure, ax


def plots(folder, label, variants, spread, compared, points):
    """Zapisuje wykresy PNG i zwraca ich nazwy."""
    saved = []

    def save(figure, name):
        figure.savefig(folder / name)
        saved.append(name)

    chosen = variants[label]
    figure, ax = axes(f"Moment pary sprężyn • {label}", "Kąt barku [°]", "Moment [kgf·cm], + unosi")
    ax.fill_between(
        ANGLES, spread.low, spread.high, color=BLUE, alpha=0.2, linewidth=0, label="zakres p5–p95"
    )
    ax.plot(ANGLES, pair_moment(ANGLES, chosen), color=BLUE, linewidth=2, label=label)
    for name, pair in variants.items():
        if name != label:
            ax.plot(ANGLES, pair_moment(ANGLES, pair), color=ORANGE, linewidth=2, linestyle="--", label=name)
    angle = turning_angle(chosen)
    ax.plot([angle], [0], "o", color=INK, markersize=6)
    ax.annotate(f"zmiana znaku {angle:.1f}°", (angle, 0), (8, 10), textcoords="offset points", color=INK)
    ax.set_xlim(15, 150)
    ax.legend(frameon=False)
    save(figure, "moment.png")
    for index, item in enumerate(compared[:-1], 1):
        figure, ax = axes(f"Moment serwa barku bez ruchu • {item.name}", "Czas [s]", "Moment [kgf·cm]")
        ax.plot(item.times, item.gravity, color=GRAY, linewidth=2, label="bez sprężyn")
        for (name, values), color in zip(item.net.items(), (BLUE, ORANGE)):
            ax.plot(item.times, values, color=color, linewidth=2, label=name)
        ax.legend(frameon=False)
        save(figure, f"trajektoria_{index}.png")
    if points:
        figure, ax = axes("Siła zmierzona i dopasowana prosta", "Długość [mm]", "Siła [N]")
        for (side, spring), color, mark in zip((("a", chosen.a), ("b", chosen.b)), (BLUE, ORANGE), "os"):
            length, force = np.array(points[side]).T
            line = np.array([length.min(), length.max()])
            ax.plot(length, force, mark, color=color, markersize=6, markeredgecolor="white")
            ax.plot(
                line,
                tension(line, spring.free_mm, spring.force_n, spring.rate_n_mm),
                color=color,
                linewidth=2,
                marker=mark,
                markevery=[],
                label=f"sprężyna {side.upper()}",
            )
        ax.legend(frameon=False)
        save(figure, "sily.png")
    return saved


def report(folder, cfg=None, measurement=None, count=20000, seed=0, draw_plots=True):
    cfg = cfg or load_config()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    base = SpringsConfig()
    fits = points = None
    if measurement:
        pair, raw = load(measurement)
        fits, points = raw["dopasowanie"], raw["punkty"]
    else:
        pair = cfg.springs
    label = "z pomiaru" if pair.measured else "założenia modelu"
    variants = {label: pair}
    if pair != base and pair.measured:
        variants["założenia modelu"] = base
    compared = list(compare(cfg, variants))
    spread = uncertainty(pair, fits, count, seed)

    write(
        folder / "katy.csv",
        [
            "bark_deg",
            *[f"{n}_{s}" for s in "AB" for n in ("dlugosc_mm", "sila_N", "moment_kgf_cm")],
            "moment_pary_kgf_cm",
            "p5_kgf_cm",
            "p50_kgf_cm",
            "p95_kgf_cm",
            "moment_boczny_kgf_cm",
        ],
        [
            [
                int(a),
                *[float(v) for s in (pair.a, pair.b) for v in (*pull(a, s)[:2], moment(a, s))],
                float(pair_moment(a, pair)),
                *map(float, band),
                float(twist(a, pair)),
            ]
            for a, *band in zip(ANGLES, spread.low, spread.middle, spread.high)
        ],
    )
    write(
        folder / "probki.csv",
        [
            "trajektoria",
            "probka",
            "czas_s",
            *[f"kat_{i}_deg" for i in range(6)],
            "bez_sprezyn_kgf_cm",
            *[f"{name.replace(' ', '_')}_kgf_cm" for name in variants],
        ],
        [
            [
                item.name,
                i,
                float(item.times[i]),
                *map(float, item.q[i]),
                float(item.gravity[i]),
                *[float(v[i]) for v in item.net.values()],
            ]
            for item in compared
            for i in range(len(item.times))
        ],
    )
    images, missing = [], False
    if draw_plots:
        try:
            images = plots(folder, label, variants, spread, compared, points)
        except ImportError:
            missing = True

    peak = {name: ANGLES[np.abs(pair_moment(ANGLES, p)).argmax()] for name, p in variants.items()}[label]
    lines = [
        "# Raport sprężyn barku",
        "",
        f"**Źródło parametrów: {pair.source}.**"
        + (
            ""
            if pair.measured
            else " Raport opisuje założenia modelu. Nie potwierdza działania zbudowanego ramienia."
        ),
        "",
        "| Sprężyna | Długość swobodna | Siła początkowa | Sztywność | Zaczep na ramieniu | Zaczep na wsporniku |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
        *[
            f"| {side} | {s.free_mm:g} mm | {s.force_n:.3g} N | {s.rate_n_mm:.3g} N/mm "
            f"| {s.arm_mm[0]:g}; {s.arm_mm[1]:g} mm | {s.bracket_mm[0]:g}; {s.bracket_mm[1]:g} mm |"
            for side, s in (("A", pair.a), ("B", pair.b))
        ],
        "",
        "## Moment pary",
        "",
        f"- Zmiana znaku przy {turning_angle(pair):.1f}° (p5–p95: {spread.turn[0]:.1f}–{spread.turn[2]:.1f}°). Powyżej tego kąta para opuszcza ramię.",
        f"- Największy moment pary: {float(pair_moment(peak, pair)):+.2f} kgf·cm przy {peak}°.",
        f"- Przy 15° zakres p5–p95 to {spread.low[0]:.2f}–{spread.high[0]:.2f} kgf·cm. Sama siła i sztywność dają rozrzut {spread.share['siła i sztywność']:.2f}, a położenie zaczepów {spread.share['zaczepy']:.2f} kgf·cm.",
        f"- Największy moment boczny z różnicy sprężyn: {float(twist(ANGLES, pair).max()):.2f} kgf·cm.",
        "",
        "Rozrzut z "
        + (
            f"błędu dopasowania i odchyłki zaczepów ±{CALIPER:g} mm"
            if fits
            else f"założonych odchyłek: siła ±{FORCE:.0%}, sztywność ±{RATE:.0%}, długość ±{FREE:g} mm, zaczepy ±{HOOK:g} mm"
        )
        + f". {count} losowań, ziarno {seed}.",
        "",
        "## Te same próbki, bez ruchu",
        "",
        "Moment serwa barku z klockiem 18 g w kgf·cm. Ostatnia kolumna to udział próbek, w których sprężyny zwiększają obciążenie serwa.",
        "",
        "| Trajektoria | Wariant | Największy | Skuteczny | Gorzej niż bez sprężyn |",
        "| --- | --- | ---: | ---: | ---: |",
        *[
            f"| {item.name} | {name} | {top:.2f} | {rms:.2f} | {'–' if name == 'bez sprężyn' else f'{worse:.0f}%'} |"
            for item in compared
            for name, top, rms, worse in item.summary()
        ],
        "",
        *[
            f"- {item.name}: {len(item.times)} próbek, największa różnica względem modelu R2: "
            + ", ".join(f"{name} {value:.1e}" for name, value in item.difference.items())
            + " kgf·cm"
            for item in compared
        ],
        "",
        "Wszystkie trzy obliczenia korzystają z tych samych mas, więc zgodność potwierdza geometrię i wzory, a nie masy.",
        "Przegląd barku to obliczenie dla stałych pozostałych osi. Nie jest trasą dla ramienia i nie sprawdza kolizji.",
    ]
    if points:
        lines += [
            "",
            "## Model a pomiar siły",
            "",
            "| Sprężyna | Średnia różnica | Największa różnica |",
            "| --- | ---: | ---: |",
        ]
        for side, spring in (("a", base.a), ("b", base.b)):
            gap = error(points[side], spring)
            lines.append(f"| {side.upper()} | {gap.mean():+.2f} N | {np.abs(gap).max():.2f} N |")
        lines += ["", "Różnica to siła zmierzona minus siła z założeń modelu."]
        lines += [f"- UWAGA {note}" for note in raw.get("uwagi", [])]
    if images:
        lines += ["", *[f"![{Path(name).stem}]({name})" for name in images]]
    lines += ["", "Pliki: katy.csv, probki.csv. Separator to średnik, znak dziesiętny to kropka."]
    (folder / "raport.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return compared, spread, missing


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--pomiar", type=Path, help="JSON z tools.measure_springs")
    parser.add_argument("--samples", type=int, default=20000, help="liczba losowań")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    try:
        missing = report(args.folder, None, args.pomiar, args.samples, args.seed)[2]
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if missing:
        print("Bez wykresów. Zainstaluj matplotlib: python -m pip install matplotlib")
    print(f"Zapisano {args.folder / 'raport.md'}")


if __name__ == "__main__":
    main()

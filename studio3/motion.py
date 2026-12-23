"""Planning tools for Studio. Work is isolated from live servo control."""

import math

import numpy as np
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
)

from host.config.tools import require
from host.simulation.assembly import assembly
from host.simulation.wires import SLACK
from host.simulation.workbench import SHAPES, Obstacle

from .checker import CollisionError
from .dynamics import NAMES, assess
from .export import table_chunks, write_with_progress
from .laws import LAWS
from .paths import Arc, polyline
from .planner import Cargo, Planner, curve, schedule, smooth
from .results import PlanKind, motion, timed
from .routing import CHOICES, SEED, search
from .screens import Dialog
from .tasks import Task

KINDS = {
    "Pick & Place": "pick",
    "Linia XYZ": "line",
    "Łuk przez punkt": "arc",
    "Krzywa Béziera": "bezier",
    "Objazd RRT-Connect": "rrt",
    "Mapa przestrzeni": "map",
    "Naroże zaokrąglone": "corner",
}


def quality(trajectory):
    """Opis trasy wygładzonej do okna wyniku."""
    data = trajectory and trajectory.quality
    if not data:
        return ""
    moments = ", ".join(f"{name.lower()} {value:.1f}" for name, value in zip(NAMES, data["momenty"]))
    return (
        f"\n{LAWS[data['profil']]}"
        f"\nOdchyłka TCP od toru {data['blad_toru_mm']:.2f} mm, przy narożu {data['naroze_mm']:.2f} mm"
        f"\nLimity: prędkość {data['predkosc_proc']:.0f}%, przyspieszenie {data['przyspieszenie_proc']:.0f}%, "
        f"szarpnięcie {data['szarpniecie_proc']:.0f}%"
        f"\nNajwiększe momenty [kgf·cm] z ładunkiem 18 g: {moments}"
        "\nPo skopiowaniu do sekwencji zostają tylko pozycje, bez tego profilu."
    )


def comparison(found):
    """Porównanie tras objazdu do okna wyniku."""
    if found is None:
        return ""
    lines = [f"\nPorównane trasy: {len(found.candidates)}, próby: {found.attempts}, bez wyniku: {found.failures}"]
    if found.timeout:
        lines.append("Limit czasu przerwał szukanie. Pokazano najlepszą z tras sprawdzonych w całości.")
    for c in found.candidates:
        lines.append(
            f"{'▶' if c is found.best else '•'} ziarno {c.seed}{', skrócona' if c.short else ''}: "
            f"{c.trajectory.duration:.2f} s, {c.trajectory.peak:.1f} kgf·cm, odstęp {c.clearance:.0f} mm"
            f"{'' if c.front else ' (gorsza od innej)'}"
        )
    return "\n".join(lines)


class Compute(Task):
    def __init__(self, cfg, options, objects):
        super().__init__()
        self.cfg, self.options, self.objects = cfg, options, objects
        self.result = None
        self.failure = None
        self.found = None  # porównane trasy objazdu

    @property
    def error(self):
        return str(self.result.error) if self.result and self.result.error else ""

    def compute(self):
        opt = self.options
        if opt["kind"] == "rrt":
            self.found = search(
                self.cfg,
                opt["start"],
                opt["end"],
                self.objects,
                margin=opt["margin"],
                weight=opt["weight"],
                seed=int(opt.get("seed", SEED)),
                attempts=int(opt.get("attempts", 3)),
                seconds=opt.get("seconds", 60.0),
                choice=opt.get("choice", "kompromis"),
                cancelled=self.isInterruptionRequested,
                tooling=True,
                slack=SLACK,
            )
            return self.found.best.trajectory
        p = Planner(
            self.cfg,
            self.objects,
            opt["margin"],
            self.isInterruptionRequested,
            opt["weight"],
            tooling=True,
            slack=SLACK,
        )
        kind = opt["kind"]
        a, b = opt["start"], opt["end"]
        if kind == "map":
            return np.array([[*point, load, float(ok)] for point, load, ok in p.cloud()])
        if kind == "pick":
            qs = p.pick(a, b, opt["width"], opt["roll"], opt["lift"])
            return schedule(p, qs, opt["width"])
        if law := opt.get("law"):
            pieces = {
                "line": lambda: polyline([a, b]),
                "arc": lambda: [Arc(a, b, opt["control"])],
                "corner": lambda: polyline([a, opt["control"], b]),
            }[kind]()
            result = smooth(p, pieces, law, opt["corner"], opt["tolerance"])
            result.quality["momenty"] = self.moments(result)
            return result
        return schedule(p, p.path(curve(a, b, opt["control"], kind)))

    def moments(self, result):
        """Największy moment osi 0–3 [kgf·cm] z pełnych brył, z ładunkiem 18 g."""
        q = np.array([row for _, row, _ in result.samples])
        dt = np.array([dt for _, _, dt in result.samples])
        dt[-1] = dt[0]
        cancel = self.isInterruptionRequested
        study = assess(self.cfg, q, dt, cancel=cancel, model="bryły")
        return np.abs(study.series()[1]).max(0).tolist()

    def run(self):
        kind = self.options["kind"]

        def plan():
            try:
                return motion(kind, self.compute())
            except CollisionError as exc:
                self.failure = exc
                raise

        self.result = timed(PlanKind.MAP if kind == "map" else PlanKind.MOTION, plan)


class Setup(Dialog):
    def __init__(self, w, mode):
        super().__init__(w)
        self.w = w
        self.setWindowTitle("Studio   /   Planowanie ruchu")
        self.job = None
        self.form = QFormLayout(self)
        self.mode = QComboBox()
        self.mode.addItems(list(KINDS))
        self.mode.setCurrentIndex(mode)
        self.form.addRow("Operacja", self.mode)
        self.source = QComboBox()
        self.source.addItem("Nowy klocek " + " × ".join(f"{v:g}" for v in w.cfg.block.size) + " mm", -1)
        for i, obj in enumerate(w.objects):
            if obj.kind == SHAPES[2]:
                self.source.addItem(f"Klocek {i + 1}   ({obj.x:.0f}, {obj.y:.0f})", i)
                if not w.motion.job and w.cad.selected == f"Obiekt {i + 1}":
                    self.source.setCurrentIndex(self.source.count() - 1)
        self.form.addRow("Przedmiot", self.source)
        self.fields = {}

        def row(key, label, values, lo, hi):
            line = QHBoxLayout()
            self.fields[key] = []
            for i, x in enumerate(values):
                s = QDoubleSpinBox()
                s.setRange(lo, hi)
                s.setDecimals(2)
                s.setValue(x)
                if len(values) == 3:
                    s.setPrefix("XYZ"[i] + "  ")
                self.fields[key].append(s)
                line.addWidget(s)
            self.form.addRow(label, line)

        x = 230 if mode == 0 else 235
        row("start", "Start TCP [mm]", [x, -85, 2], -800, 800)
        row("end", "Cel TCP [mm]", [x, 85, 2], -800, 800)
        row("control", "Punkt krzywej [mm]", [275, 0, 42], -800, 800)
        row("lift", "Podniesienie [mm]", [42], 5, 250)
        row("margin", "Margines przeszkód [mm]", [5], 0, 100)
        row("weight", "Waga obciążenia", [0.5], 0, 5)
        self.law = QComboBox()
        self.form.addRow("Profil prędkości", self.law)
        row("corner", "Tolerancja naroża [mm]", [5], 0, 100)
        row("tolerance", "Tolerancja toru [mm]", [0.5], 0.05, 20)
        row("attempts", "Próby objazdu", [3], 1, 50)
        row("seconds", "Limit czasu [s]", [60], 1, 600)
        row("seed", "Ziarno losowania", [SEED], 0, 99999)
        for key in ("attempts", "seed"):
            self.fields[key][0].setDecimals(0)
        self.choice = QComboBox()
        for key, title in CHOICES.items():
            self.choice.addItem(title, key)
        self.form.addRow("Wybór trasy", self.choice)
        self.demo = QCheckBox("Dodaj przeszkodę 24 × 24 × 80 mm w (235, 0)")
        self.form.addRow(self.demo)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setMinimumWidth(420)
        self.form.addRow(self.hint)
        self.go = QPushButton("Oblicz i pokaż")
        self.go.setObjectName("primary")
        self.go.clicked.connect(self.launch)
        self.cancel = QPushButton("Anuluj")
        self.cancel.clicked.connect(self.reject)
        self.form.addRow(self.cancel, self.go)
        self.collision = QPushButton("Pokaż kolizję")
        self.collision.clicked.connect(self.review)
        self.collision.hide()
        self.form.addRow(self.collision)
        self.mode.currentIndexChanged.connect(self.offer_laws)
        self.mode.currentIndexChanged.connect(self.update_form)
        self.law.currentIndexChanged.connect(self.update_form)
        self.offer_laws()
        self.source.currentIndexChanged.connect(self.update_form)
        self.update_form()

    def offer_laws(self):
        kind = KINDS[self.mode.currentText()]
        self.law.blockSignals(True)
        self.law.clear()
        if kind != "corner":
            self.law.addItem("Między punktami trasy", "")
        if kind in ("line", "arc", "corner"):
            for key, title in LAWS.items():
                self.law.addItem(title, key)
        self.law.blockSignals(False)

    def update_form(self):
        kind = KINDS[self.mode.currentText()]
        pick = kind == "pick"
        self.source.setEnabled(pick)
        idx = self.source.currentData()
        self.law.setEnabled(self.law.count() > 1)
        self.choice.setEnabled(kind == "rrt")
        law = self.law.currentData()
        for key, fields in self.fields.items():
            for s in fields:
                s.setEnabled(
                    key == "margin"
                    or (key == "weight" and kind in ("pick", "rrt"))
                    or (key == "start" and kind != "map" and (not pick or idx < 0))
                    or (key == "end" and kind != "map")
                    or (key == "control" and kind in ("arc", "bezier", "corner"))
                    or (key in ("attempts", "seconds", "seed") and kind == "rrt")
                    or (key == "corner" and kind == "corner")
                    or (key == "tolerance" and bool(law))
                    or (key == "lift" and pick)
                )
        if pick and idx >= 0:
            item = self.w.objects[idx]
            for s, v in zip(self.fields["start"], [item.x, item.y, item.z + 2]):
                s.setValue(v)
        self.hint.setText(
            {
                "pick": "Start nad klockiem. Dla stołu ustaw Z = 2 mm. Chwyt pionowy, obrót razem z podstawą. Objazd dotyczy transportu.",
                "map": "Próbki kątów czterech osi. Kolor pokazuje obciążenie i kolizje. Widok wymaga OpenGL.",
                "rrt": "Planowanie między dwiema pozycjami TCP. Gdy droga jest wolna, używany jest bezpośredni ruch osi. Po limicie czasu zostaje najlepsza znaleziona trasa.",
                "corner": "Dwa odcinki: start, punkt krzywej, cel. Tolerancja 0 oznacza postój w narożu.",
            }.get(kind, "Pionowy chwytak. Trasa jest odrzucana po wykryciu kolizji.")
        )

    def launch(self):
        opts = {
            k: [s.value() for s in fields] if len(fields) > 1 else fields[0].value()
            for k, fields in self.fields.items()
        }
        opts.update(kind=KINDS[self.mode.currentText()], width=25, roll=90, law=self.law.currentData())
        opts["choice"] = self.choice.currentData()
        try:
            require(self.w.cfg.tool, "klocek" if opts["kind"] == "pick" else "ruch")
        except ValueError as exc:
            self.hint.setText(str(exc))
            return
        objects = list(self.w.objects)
        if opts["kind"] == "pick" and self.source.currentData() >= 0:
            item = objects.pop(self.source.currentData())
            opts["roll"] = (math.degrees(math.atan2(item.y, item.x)) - item.yaw + 90) % 180
        if self.demo.isChecked():
            block = Obstacle(SHAPES[0], 235, 0, 0, 24, 24, 80, 0)
            if block not in objects:
                objects.append(block)
        self.collision.hide()
        self.job = Compute(self.w.cfg, opts, objects)
        self.job.finished.connect(self.complete)
        self.go.setEnabled(False)
        for obj in self.findChildren(QDoubleSpinBox) + [self.source, self.mode, self.demo, self.law, self.choice]:
            obj.setEnabled(False)
        self.hint.setText("Obliczanie i kontrola kolizji…")
        self.job.start()

    def complete(self):
        if self.job.error:
            self.update_form()
            self.mode.setEnabled(True)
            self.demo.setEnabled(True)
            self.go.setEnabled(True)
            self.hint.setText(self.job.error)
            self.collision.setVisible(self.w.motion.collided(self.job.failure))
        else:
            self.accept()

    def review(self):
        self.reject()
        self.w.motion.open_review()

    def done(self, code):
        if self.job:
            self.job.shutdown()
        super().done(code)


class Motion:
    def __init__(self, w):
        self.w = w
        self.job = None
        self.payload = None
        self.trajectory = None
        self.cloud = None
        self.phase = ""
        self.label = ""
        self.collision = None  # ostatnia odrzucona trasa
        self.review = None
        m = w.commands.menu("Ruch")
        add = w.commands.add
        for i, (title, kind) in enumerate(KINDS.items()):
            add(f"motion.{kind}", title, lambda index=i: self.open(index), m)
        m.addSeparator()
        w.commands.place("scene.load", m)
        self.replay = add("motion.replay", "Odtwórz plan", self.play, m)
        self.copy = add("motion.copy", "Kopiuj pozycje do sekwencji", self.copy_rows, m)
        self.export = add("motion.csv", "Eksportuj próbki CSV", self.write_csv, m)
        self.report = add("motion.result", "Wynik planowania", self.details, m)
        self.show_hit = add("motion.collision", "Pokaż ostatnią kolizję…", self.open_review, m)
        self.show_hit.setEnabled(False)
        add("motion.clear", "Wyczyść podgląd", self.clear, m)
        self.clear()

    @property
    def objects(self):
        if self.review:
            return self.review.error.objects
        return self.job.objects if self.job else self.w.objects

    @property
    def path(self):
        if self.review:
            return self.review.xyz
        return self.trajectory.xyz if self.trajectory else ()

    def collided(self, error):
        """Zapamiętuje trasę do kolizji. Inne błędy pomija."""
        if not isinstance(error, CollisionError) or error.conflict is None or not error.samples:
            return False
        self.collision = error
        self.show_hit.setEnabled(True)
        return True

    def open_review(self):
        from .review import Review

        if self.collision is None:
            return
        self.w.stop()
        self.clear()
        self.w.options["stl"].setChecked(True)
        self.w.cad.explode.setChecked(False)
        self.w.enter()
        self.review = Review(self.w, self.collision)
        self.review.display()
        self.review.show()

    def close_review(self):
        if self.review:
            self.review.close()

    def expose(self, q, load, label):
        """Pokazuje próbkę odrzuconej trasy z klockiem."""
        parts, tip, _ = assembly(q, self.w.cfg)
        self.payload = Cargo(load.at(parts, tip)) if load is not None else None
        self.label = label
        self.w.pose(q)
        self.w.refresh.start()

    def conceal(self, review):
        if self.review is review:
            self.review = self.payload = None
            self.label = ""
            self.w.pose(review.origin)
            self.w.refresh.start()

    def clear(self):
        self.close_review()
        if self.job:
            self.w.stop()
        self.job = self.payload = self.trajectory = self.cloud = None
        self.phase = ""
        self.label = ""
        for a in [self.replay, self.copy, self.report, self.export]:
            a.setEnabled(False)
        self.w.refresh.start()

    def open(self, mode):
        self.w.stop()
        dialog = Setup(self.w, mode)
        if dialog.exec():
            self.show(dialog.job)
        dialog.deleteLater()

    def show(self, job):
        cfg = getattr(job, "cfg", None)
        if cfg is not None and cfg.tool.fingerprint != self.w.cfg.tool.fingerprint:
            raise ValueError("Plan powstał dla innego narzędzia. Oblicz go ponownie")
        self.clear()
        w = self.w
        self.job = job
        w.options["stl"].setChecked(True)
        w.options["focus"].setChecked(False)
        w.options["cloud"].setChecked(False)
        w.cad.explode.setChecked(False)
        w.enter()
        w.draw()
        self.report.setEnabled(True)
        self.export.setEnabled(True)
        if job.options["kind"] == "map":
            self.cloud = job.result.data
            ok = self.cloud[:, 4].sum()
            self.label = f"Mapa   •   {int(ok)} / {len(self.cloud)} próbek bez kolizji"
            if w.cad.active:
                w.cad.preset("Izometria")
                w.cad.r.camera.span = 1320
                w.cad.r.camera.center = np.array([80.0, 0.0, 170.0])
            else:
                QMessageBox.information(w, "Mapa", self.label + "\nDo wizualizacji włącz OpenGL.")
            w.refresh.start()
        else:
            self.trajectory = job.result.data
            self.replay.setEnabled(True)
            self.copy.setEnabled(True)
            t = self.trajectory
            self.label = f"{'Objazd RRT' if t.detour else 'Trasa'}   •   {len(t.rows)} pozycji   •   {t.duration:.2f} s   •   {t.peak:.1f} kgf·cm"
            if w.cad.active:
                w.cad.preset("Perspektywa")
            if not self.play():
                return
        w.statusBar().showMessage(self.label, 9000)

    def write_csv(self):
        path = QFileDialog.getSaveFileName(self.w, "Dane symulacji", "ruch.csv", "CSV (*.csv)")[0]
        if path:
            header, table = self.table()
            write_with_progress(self.w, path, table_chunks(header, table), 1 + len(table) // 500)

    def table(self):
        if self.cloud is not None:
            return "x_mm;y_mm;z_mm;bark_kgf_cm;bez_kolizji", self.cloud
        rows = []
        t = 0
        for (i, q, dt), xyz in zip(self.trajectory.samples, self.path):
            rows.append([t, i + 1, *q, *xyz])
            t += dt
        return "t_s;wezel;os1_deg;os2_deg;os3_deg;os4_deg;os5_deg;os6_deg;x_mm;y_mm;z_mm", np.array(rows)

    def details(self):
        QMessageBox.information(
            self.w,
            "Plan",
            self.label + f"\nMargines {self.job.options['margin']:g} mm"
            + (
                f"\nOdstęp od odłożonego klocka przy odsuwaniu {self.trajectory.release:.1f} mm"
                if self.trajectory and self.trajectory.release is not None
                else ""
            )
            + quality(self.trajectory)
            + comparison(getattr(self.job, "found", None))
            + "\nModel offline.",
        )

    def copy_rows(self):
        if (
            QMessageBox.question(
                self.w,
                "Sekwencja",
                "Zastąpić sekwencję pozycjami planu? Zachowamy czasy węzłów bez animacji klocka.",
            )
            == QMessageBox.Yes
        ):
            times = [self.w.delay / 1000] + [0.0] * (len(self.trajectory.rows) - 1)
            for i, _, dt in self.trajectory.samples:
                if i + 1 < len(times):
                    times[i + 1] += dt
            self.w.edit_rows([list(q) for q in self.trajectory.rows], times)
            self.w.tooling.accept()
            self.w.enter("Sekwencja")

    def play(self):
        if self.trajectory.tool != self.w.cfg.tool.fingerprint:
            raise ValueError("Plan powstał dla innego narzędzia. Oblicz go ponownie")
        self.w.enter()

        def stream(frames):
            for (index, _, _), (q, dt) in zip(self.trajectory.samples, frames, strict=True):
                self.phase = self.trajectory.phase(index)
                self.payload = self.trajectory.held(index, q, self.w.cfg)
                yield q, dt

        return self.w.play(((q, dt) for _, q, dt in self.trajectory.samples), stream, collision=False)

"""Isolated PyBullet runs with scrub-able previews. No serial device is opened."""

import json

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QTextBrowser,
)

from host.simulation.materials import SURFACES

from . import __version__
from .export import write
from .grasp import Trial, grasp
from .physics import DT, arm, grip, stability, tower, transport
from .screens import Dialog
from .tasks import Task


def lift(cfg, record=None, pad="guma", **params):
    return grasp(cfg, Trial(pad=pad, **params), record)


# key, label, default, minimum, maximum
CASES = [
    (
        "Ramię • utrzymanie i ruch",
        arm,
        [
            ("delay_ms", "Opóźnienie [ms]", 40, 0, 2000),
            ("lag_ms", "Stała czasowa serwa [ms]", 0, 0, 1000),
            ("deadband_deg", "Martwa strefa serwa [°]", 0, 0, 15),
            ("backlash_deg", "Luz całkowity [°]", 1, 0, 15),
            ("limit", "Moment na oś [Nm]", 2.2, 0, 10),
            ("payload", "Ładunek [g]", 18, 0, 500),
            ("speed", "Prędkość [rad/s]", 2, 0.1, 5),
            ("acceleration", "Przyspieszenie [rad/s²]", 8, 0.1, 50),
        ],
    ),
    (
        "Chwyt • poślizg",
        grip,
        [
            ("mu", "Tarcie μ", 0.6, 0, 2),
            ("mass", "Masa [g]", 18, 1, 200),
            ("normal", "Nacisk jednej szczęki [N]", 0.6, 0, 10),
            ("acceleration", "Przyspieszenie [m/s²]", 4, 0, 100),
        ],
    ),
    (
        "Jenga • stabilność",
        tower,
        [
            ("force", "Siła pozioma [N]", 1.5, 0, 10),
            ("levels", "Liczba pięter", 9, 2, 18),
            ("mu", "Tarcie μ", 0.55, 0, 2),
        ],
    ),
]
CASES.extend(
    [
        (
            "Transport • ruch z edytora",
            transport,
            [
                ("seconds", "Minimalny czas [s]", 2, 0.25, 6),
                *CASES[1][2][:3],
            ],
        ),
        ("Jenga • cztery kierunki", stability, CASES[2][2]),
        (
            "Chwyt • ze stołu",
            lift,
            [
                ("torque_ncm", "Moment na zębatce [N·cm]", 1.8, 0, 50),
                ("close_mm", "Zadane rozwarcie [mm]", 20, 5, 37),
                ("mass_g", "Masa [g]", 18, 1, 500),
                ("acceleration", "Przyspieszenie [m/s²]", 4, 0, 100),
                ("delay_ms", "Opóźnienie serwa [ms]", 40, 0, 2000),
                ("lag_ms", "Stała czasowa serwa [ms]", 50, 0, 1000),
                ("deadband_deg", "Martwa strefa serwa [°]", 1, 0, 15),
            ],
        ),
    ]
)
LABELS = {
    "lokiec_Nm": "Żądany szczyt łokcia [Nm]",
    "nadgarstek_Nm": "Żądany szczyt nadgarstka [Nm]",
    "odchylka_zadania_deg": "Odchyłka sygnału [°]",
    "szczyt_a": "Szczyt przyspieszenia [m/s²]",
    "przesuniecie_mm": "Maks. dryf XY [mm]",
    "przechyl_deg": "Maks. przechył [°]",
    "zaliczone": "Zaliczone kierunki z 4",
    "max_dryf": "Seria • maks. dryf [mm]",
    "max_kat": "Seria • maks. przechył [°]",
    **{f"spadlo_{a}": f"Spadło • {a}°" for a in (0, 90, 180, 270)},
    "analitycznie_Nm": "Grawitacja • wzór [Nm]",
    "bullet_Nm": "Grawitacja • Bullet [Nm]",
    "roznica_Nm": "Różnica [Nm]",
    "po_sprezynie_Nm": "Bark na starcie [Nm]",
    "szczyt_Nm": "Żądany szczyt barku [Nm]",
    "silnik_Nm": "Szczyt napędu barku [Nm]",
    "nasycenie_s": "Czas ograniczenia [s]",
    "blad_stopnie": "Błąd końcowy 3 osi [°]",
    "predkosc_rad_s": "Maks. prędkość [rad/s]",
    "przyspieszenie_rad_s2": "Maks. przyspieszenie [rad/s²]",
    "poslizg_mm": "Maks. przemieszczenie [mm]",
    "kontakt": "Obie szczęki w kontakcie",
    "utrata_s": "Wypadnięcie [s]",
    "zapas_N": "Zapas tarcia • wzór [N]",
    "prog_m_s2": "Próg statyczny [m/s²]",
    "spadlo": "Klocki obniżone o ponad 20 mm",
    "wysokosc_mm": "Najwyższy środek [mm]",
    "impuls_Ns": "Impuls [Ns]",
    "nacisk_N": "Nacisk po zamknięciu [N]",
    "nacisk_limit_N": "Nacisk z momentu serwa [N]",
    "szczyt_nacisku_N": "Szczyt nacisku [N]",
    "ugiecie_mm": "Ugięcie okładziny [mm]",
    "tarcie": "Tarcie okładzina–drewno",
    "uniesienie_mm": "Uniesienie [mm]",
    "poslizg_s": "Początek poślizgu [s]",
    "poslizg_faza": "Faza poślizgu",
    "utrzymany": "Klocek utrzymany",
}
TRACES = [
    ("Kąt barku [°]", "Moment napędu [Nm]"),
    ("Przemieszczenie maks. [mm]", "Przyspieszenie [m/s²]"),
    ("Spadło", "Punkty kontaktu"),
    ("Poślizg [mm]", "Przyspieszenie TCP [m/s²]"),
    ("Spadło • 270°", "Kontakty • 270°"),
    ("Nacisk szczęki [N]", "Poślizg [mm]"),
]


class Run(Task):
    def __init__(self, index, params, cfg):
        super().__init__()
        self.index = index
        self.params = params
        self.cfg = cfg
        self.frames = []
        self.data = []
        self.error = ""
        self.result = {}

    def record(self, b, step, center, distance, values):
        if self.isInterruptionRequested():
            raise InterruptedError("Przerwano")
        view = b.computeViewMatrixFromYawPitchRoll(center, distance, 18, -22, 0, 2)
        proj = b.computeProjectionMatrixFOV(48, 1.6, 0.005, 5)
        _, _, pixels, _, mask = b.getCameraImage(480, 300, view, proj, renderer=b.ER_TINY_RENDERER, shadow=1)
        rgb = np.asarray(pixels, dtype=np.uint8).reshape(300, 480, 4).copy()
        rgb[np.asarray(mask).reshape(300, 480) < 0] = [15, 26, 38, 255]
        self.frames.append(QImage(rgb.data, 480, 300, QImage.Format_RGBA8888).copy())
        self.data.append([(step + 1) * DT, *map(float, values)])

    def run(self):
        try:
            args = dict(self.params)
            if self.index in (0, 3, 5):
                args["cfg"] = self.cfg
            self.result = CASES[self.index][1](record=self.record, **args)
        except ImportError as exc:
            self.error = f"Brakuje biblioteki fizyki ({exc}). Uruchom FIZYKA.cmd lub zainstaluj requirements-physics.txt."
        except Exception as exc:  # noqa: BLE001 - native exceptions must reach the UI
            self.error = str(exc)


class Lab(Dialog):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.job = None
        self.setWindowTitle(f"Studio {__version__}   /   Laboratorium fizyki")
        self.timer = QTimer(self, interval=42)
        self.timer.timeout.connect(self.tick)
        grid = QGridLayout(self)
        self.mode = QComboBox()
        self.mode.addItems([c[0] for c in CASES])
        grid.addWidget(self.mode, 0, 0)
        self.form = QFormLayout()
        grid.addLayout(self.form, 1, 0)
        self.preview = QLabel("Ustaw parametry i uruchom próbę")
        self.preview.setMinimumSize(480, 300)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet("background:#0f1a26;color:#9beedb;border-radius:6px")
        grid.addWidget(self.preview, 0, 1, 3, 3)
        self.start = QPushButton("Uruchom próbę")
        self.start.setObjectName("primary")
        self.start.clicked.connect(self.launch)
        grid.addWidget(self.start, 2, 0)
        self.results = QTextBrowser()
        self.results.setMinimumWidth(276)
        grid.addWidget(self.results, 3, 0, 4, 1)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.valueChanged.connect(self.show_frame)
        self.slider.sliderPressed.connect(self.timer.stop)
        grid.addWidget(self.slider, 3, 1, 1, 3)
        self.graph = QLabel()
        grid.addWidget(self.graph, 4, 1, 1, 3)
        self.trace = QLabel()
        grid.addWidget(self.trace, 5, 1, 1, 3)
        self.replay = QPushButton("Odtwórz / pauza")
        self.replay.clicked.connect(self.play)
        grid.addWidget(self.replay, 6, 1)
        self.save = QPushButton("Raport JSON")
        self.save.clicked.connect(self.export)
        grid.addWidget(self.save, 6, 2)
        self.cancel = QPushButton("Zamknij")
        self.cancel.clicked.connect(self.reject)
        grid.addWidget(self.cancel, 6, 3)
        self.mode.currentIndexChanged.connect(self.configure)
        self.configure(0)

    def clear_run(self):
        self.timer.stop()
        self.job = None
        for widget in (self.replay, self.slider, self.save):
            widget.setEnabled(False)
        self.preview.setText("Ustaw parametry i uruchom próbę")
        self.trace.clear()
        self.graph.clear()

    def configure(self, i):
        self.clear_run()
        while self.form.rowCount():
            self.form.removeRow(0)
        self.inputs = {}
        for key, title, x, lo, hi in CASES[i][2]:
            spin = QDoubleSpinBox()
            spin.setDecimals(0 if key == "levels" else 2)
            spin.setRange(lo, hi)
            spin.setValue(x)
            spin.setSingleStep(0.1 if hi <= 10 else 1)
            self.inputs[key] = spin
            self.form.addRow(title, spin)
        if i == 5:
            self.pad = QComboBox()
            self.pad.addItems([name for name in SURFACES if name not in ("drewno", "stół")])
            self.form.addRow("Okładzina", self.pad)
        if i == 0:
            self.spring = QCheckBox("Sprężyny barku")
            self.spring.setChecked(True)
            self.move = QCheckBox("Cel z zaznaczonej pozycji")
            self.move.setEnabled(self.w.listing.currentRow() >= 0)
            self.form.addRow(self.spring)
            self.form.addRow(self.move)
        self.results.setPlainText(
            [
                "Start z bieżących kątów. Wybierz wcześniej wiersz sekwencji, aby zadać ruch trzech osi.",
                "Próba w układzie chwytaka. Tarcie i nacisk utrzymują klocek bez przypięcia.",
                "Siła działa przez 0,2 s na górną część wieży po 0,5 s osiadania.",
                "Ustaw chwytak na ≤25 mm i zaznacz cel w sekwencji. Klocek 25 mm, stała orientacja szczęk.",
                "Cztery próby. Limit dryfu 5 mm i przechyłu 10°. Podgląd i dane pojedynczej próby dotyczą 270°.",
                "Klocek 25 mm leży na stole. Szczęki zamykają się, unoszą go o 60 mm, a potem rozpędzają i hamują.",
            ][i]
        )

    def controls(self, on):
        for widget in (self.mode, self.start, *self.inputs.values()):
            widget.setEnabled(on)
        if self.mode.currentIndex() == 5:
            self.pad.setEnabled(on)
        if self.mode.currentIndex() == 0:
            self.spring.setEnabled(on)
            self.move.setEnabled(on and self.w.listing.currentRow() >= 0)

    def launch(self):
        self.clear_run()
        i = self.mode.currentIndex()
        params = {k: s.value() for k, s in self.inputs.items()}
        if i == 0:
            params.update(q=list(self.w.q), compensate=self.spring.isChecked())
            if self.move.isChecked():
                params["target"] = list(self.w.rows[self.w.listing.currentRow()])
        if i == 3:
            row = self.w.listing.currentRow()
            if row < 0:
                self.results.setPlainText("Zaznacz pozycję docelową w sekwencji przed otwarciem próby.")
                return
            params.update(q=list(self.w.q), target=list(self.w.rows[row]))
        if i == 5:
            params["pad"] = self.pad.currentText()
        if i in (2, 4):
            params["levels"] = int(params["levels"])
        self.controls(False)
        self.preview.setText("Obliczanie kontaktów i klatek…")
        self.results.clear()
        self.job = Run(i, params, self.w.cfg)
        self.job.finished.connect(self.complete)
        self.job.start()

    def complete(self):
        self.controls(True)
        job = self.job
        if job.error:
            self.preview.setText("Próba niezakończona")
            self.results.setPlainText(job.error)
            return
        rows = []
        for key, value in job.result.items():
            val = (
                "—"
                if value is None
                else ("tak" if value else "nie")
                if isinstance(value, bool)
                else value or "—"
                if isinstance(value, str)
                else f"{value:.5g}"
            )
            rows.append(f"<tr><td>{LABELS[key]}</td><td align=right><b>{val}</b></td></tr>")
        self.results.setHtml('<b>Wynik końcowy</b><table width="100%">' + "".join(rows) + "</table>")
        self.slider.setRange(0, len(job.frames) - 1)
        for widget in (self.replay, self.slider, self.save):
            widget.setEnabled(True)
        self.slider.setValue(0)
        self.show_frame(0)
        self.timer.start()

    def show_frame(self, i):
        job = self.job
        self.preview.setPixmap(QPixmap.fromImage(job.frames[i]))
        t, a, b = job.data[i]
        x, y = TRACES[job.index]
        self.plot(job, i)
        self.trace.setText(f"{t:.3f} s     •     {x}   {a:.3f}\n{y}   {b:.3f}")

    def plot(self, job, i):
        from PySide6.QtGui import QColor, QPainter, QPen

        values = np.array(job.data)[:, 1]
        lower, upper = min(values), max(values)
        span = max(upper - lower, 0.001)
        plot = QPixmap(480, 80)
        plot.fill(QColor("#0f1a26"))
        p = QPainter(plot)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor("#aac1d2"))
        p.drawText(6, 15, TRACES[job.index][0])
        x = np.linspace(7, 471, len(values)).round().astype(int)
        y = (70 - 45 * (values - lower) / span).round().astype(int)
        p.setPen(QPen(QColor("#4de1c7"), 2))
        for j in range(1, len(x)):
            p.drawLine(x[j - 1], y[j - 1], x[j], y[j])
        p.setPen(QColor("#ffbc60"))
        p.drawLine(x[i], 20, x[i], 75)
        p.end()
        self.graph.setPixmap(plot)

    def tick(self):
        if self.slider.value() >= self.slider.maximum():
            self.timer.stop()
        else:
            self.slider.setValue(self.slider.value() + 1)

    def play(self):
        if self.timer.isActive():
            self.timer.stop()
        else:
            if self.slider.value() == self.slider.maximum():
                self.slider.setValue(0)
            self.timer.start()

    def export(self):
        path = QFileDialog.getSaveFileName(self, "Raport", "fizyka.json", "JSON (*.json)")[0]
        if not path:
            return
        try:
            write(path, [self.report()])
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Raport", str(exc))

    def report(self):
        j = self.job
        return json.dumps(
            dict(
                proba=CASES[j.index][0],
                parametry=j.params,
                krok_s=DT,
                wyniki=j.result,
                kolumny=["t_s", *TRACES[j.index]],
                przebieg=j.data,
            ),
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
        ).encode()

    def done(self, code):
        self.timer.stop()
        if self.job:
            self.job.shutdown()
        super().done(code)


def install(w):
    menu = w.commands.menu("Fizyka")

    def launch(index):
        w.stop()
        dialog = Lab(w)
        dialog.mode.setCurrentIndex(index)
        dialog.exec()
        dialog.deleteLater()

    def audit():
        from .mechanics import audit_scene

        w.stop()
        QMessageBox.information(w, "Osprzęt i przewody", audit_scene(w.cfg, w.q, w.motion.objects))

    w.commands.add("physics.audit", "Sprawdź osprzęt i przewody", audit, menu)
    for i, case in enumerate(CASES):
        w.commands.add(f"physics.{i}", case[0], lambda index=i: launch(index), menu)

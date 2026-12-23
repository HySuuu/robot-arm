"""Versioned offline documents and crash copies. Views and previews stay separate."""

import json
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFileDialog, QTabBar

from host.config.tools import parse
from host.simulation.show import validate
from host.simulation.tooling import verify
from host.simulation.workbench import Obstacle, read_scene, record
from host.vision.sorting import COLORS, SHAPES_2D, Item

from .blocks import OPS
from .export import write
from .flow import Sensors, from_data
from .trajectory import check_pose

LIMIT = 32_000_000


def dump(data):
    return json.dumps(data, allow_nan=False, ensure_ascii=False, separators=(",", ":"))


def atomic(path, raw):
    data = raw.encode()
    if len(data) > LIMIT:
        raise ValueError("Projekt przekracza 32 MB")
    write(path, [data])


def objects(data):
    result = []
    for fields in data:
        if "color" in fields:
            item = Item(**fields)
            if item.color not in COLORS or item.shape not in SHAPES_2D:
                raise ValueError("Niewłaściwy kolor lub kształt")
        else:
            item = Obstacle(**fields)
        result.append(item)
    return result


def blank(cfg, delay):
    return dict(
        format="robotarm",
        version=1,
        pose=list(cfg.rest_angles),
        rows=[],
        times=[],
        delay=delay,
        objects=[],
        blocks=[],
        clips={},
        layers={},
        camera=[35, 24, 1.18, -58, 24, False, 690, 100.0, 0.0, 122.0, False, True],
    )


def check_program(cfg, blocks, clips):
    """Validate the block program and the recorded motions it may use."""
    if not isinstance(blocks, list):
        raise ValueError("Wymagana lista")
    if not isinstance(clips, dict):
        raise ValueError("Błędna biblioteka")
    for name, clip in clips.items():
        if not name or not isinstance(clip, list) or not clip:
            raise ValueError("Błędne nagranie")
        for q in clip:
            if not isinstance(q, list):
                raise ValueError("Błędna pozycja")
            check_pose(cfg, q)
    for row in blocks:
        if not isinstance(row, list) or len(row) != 2 or row[0] not in OPS or not isinstance(row[1], str):
            raise ValueError("Nieznany blok")


def read_tool(data):
    """Profil narzędzia z projektu i skrót narzędzia, dla którego powstała sekwencja."""
    if not isinstance(data, dict) or set(data) != {"profile", "made"} or not isinstance(data["made"], str):
        raise ValueError("Błędne narzędzie projektu")
    tool = parse(data["profile"])
    verify(tool)
    return tool, data["made"]


def read_flow(data):
    """Program graficzny z projektu i przebiegi symulowanych czujników."""
    if not isinstance(data, dict) or set(data) != {"program", "sensors"} or not isinstance(data["sensors"], dict):
        raise ValueError("Błędny program graficzny")
    return from_data(data["program"]), Sensors(data["sensors"])


def decode(path, cfg, delay):
    path = Path(path)
    if path.stat().st_size > LIMIT:
        raise ValueError("Projekt przekracza 32 MB")
    base = blank(cfg, delay)
    try:
        d = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(d, list):
            moves = validate(d, cfg)
            base.update(rows=[r[1:] for r in moves], times=[r[0] for r in moves])
            return base
        if not isinstance(d, dict):
            raise ValueError("Nieznany dokument")
        # Pole istnieje tylko wtedy, gdy projekt nie używa domyślnego profilu Jenga.
        tool = d.pop("tool", None)
        if tool is not None:
            read_tool(tool)
        # Pole istnieje tylko wtedy, gdy projekt ma program graficzny.
        flow = d.pop("flow", None)
        if flow is not None:
            read_flow(flow)
        if "format" not in d:
            if "objects" in d and "pose" not in d:
                base["objects"] = [record(o) for o in read_scene(path)]
                return base
            if set(d) != {"pose", "rows"}:
                raise ValueError("Nieznana wersja projektu")
            d = {**base, **d, "times": [delay / 1000] * len(d["rows"])}
        if d["format"] != "robotarm" or d["version"] != 1 or set(d) != set(base):
            raise ValueError("Nieobsługiwana wersja projektu")
        if type(d["delay"]) is not int or not 50 <= d["delay"] <= 5000:
            raise ValueError("Błędny czas pozycji")
        if any(not isinstance(d[key], list) for key in ("rows", "times", "blocks", "objects")):
            raise ValueError("Wymagana lista")
        if len(d["rows"]) != len(d["times"]) or any(
            type(t) not in (int, float) or not 0 < t <= 600 for t in d["times"]
        ):
            raise ValueError("Błędne czasy sekwencji")
        if not isinstance(d["layers"], dict) or any(type(v) is not bool for v in d["layers"].values()):
            raise ValueError("Błędne warstwy")
        camera = d["camera"]
        if (
            not isinstance(camera, list)
            or len(camera) != 12
            or any(
                type(x) is not bool
                if i in (5, 10, 11)
                else type(x) not in (int, float) or not -1e8 <= x <= 1e8
                for i, x in enumerate(camera)
            )
            or not 0.25 <= camera[2] <= 5
            or not 50 <= camera[6] <= 3600
        ):
            raise ValueError("Błędne ustawienia kamery")
        objects(d["objects"])
        check_program(cfg, d["blocks"], d["clips"])
        for group in ([d["pose"]], d["rows"]):
            for q in group:
                if not isinstance(q, list):
                    raise ValueError("Błędna pozycja")
                check_pose(cfg, q)
        if tool is not None:
            d["tool"] = tool
        if flow is not None:
            d["flow"] = flow
        return d
    except (TypeError, KeyError, OverflowError, RecursionError) as e:
        raise ValueError("Uszkodzony projekt") from e


class Projects:
    def __init__(self, w):
        self.w = w
        self.folder = Path(w.settings.fileName()).parent / "Studio3-recovery"
        # Native QSettings on Windows stores a registry key, not a path.
        if not self.folder.is_absolute():
            from PySide6.QtCore import QStandardPaths

            self.folder = (
                Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
                / "Studio3-recovery"
            )
        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setTabsClosable(True)
        bar = w.addToolBar("Projekty")
        bar.setObjectName("projects")
        w.panels.addAction(bar.toggleViewAction())
        w.commands.add("project.new", "Nowy projekt", self.new, w.actions, bar, key="Ctrl+N").setIconText("+")
        bar.addWidget(self.tabs)
        w.commands.add("project.recover", "Odzyskaj autosave…", self.recover, w.actions)
        self.docs = []
        self.index = -1
        self.add(w.snapshot(), "Nowy")
        self.tabs.currentChanged.connect(self.switch)
        self.tabs.tabCloseRequested.connect(self.close)
        self.timer = QTimer(w, interval=30000)
        self.timer.timeout.connect(lambda: w.guard(self.backup))
        self.timer.start()
        if self.folder.exists() and any(self.folder.glob("*.robotarm")):
            w.statusBar().showMessage("Dostępna kopia • Studio → Odzyskaj autosave…", 20000)

    def recover(self):
        p = QFileDialog.getOpenFileName(self.w, "Odzyskaj projekt", str(self.folder), "Studio (*.robotarm)")[
            0
        ]
        if p:
            self.w.guard(lambda: self.w.load(p, recovered=True))

    def add(self, raw, title, dirty=False):
        self.docs.append(
            dict(raw=raw, saved=None if dirty else raw, backup=self.folder / (uuid4().hex + ".robotarm"))
        )
        self.tabs.addTab(title)
        if self.index < 0:
            self.index = 0
        self.tabs.setCurrentIndex(len(self.docs) - 1)

    def new(self):
        self.add(dump(blank(self.w.cfg, self.w.delay)), "Nowy")

    def capture(self):
        w = self.w
        w.console.halt()
        self.docs[self.index].update(raw=w.snapshot(), saved=w.saved)

    def switch(self, index):
        if index < 0 or index == self.index:
            return
        if self.index >= 0:
            self.capture()
            self.w.guard(self.backup)
        self.index = index
        w = self.w
        doc = self.docs[index]
        data = json.loads(doc["raw"])
        w.motion.clear()
        w.history.clear()
        w.tooling.restore(data.get("tool"))
        w.delay = data["delay"]
        w.populate(data["rows"], data["times"])
        w.pose(data["pose"])
        w.objects = objects(data["objects"])
        w.console.restore(data["blocks"], data["clips"])
        w.flow.restore(data.get("flow"))
        for key, action in w.options.items():
            action.setChecked(data["layers"].get(key, key in ("stl", "equipment", "wires", "zones")))
        w.cad.restore_camera(data["camera"])
        w.saved = doc["saved"]
        if doc["raw"] == doc["saved"]:
            w.saved = w.snapshot()
        w.enter()

    def backup(self):
        w = self.w
        if w.timer.isActive() or w.console.recording:
            return
        raw = w.snapshot()
        path = self.docs[self.index]["backup"]
        if raw != w.saved:
            self.folder.mkdir(parents=True, exist_ok=True)
            atomic(path, raw)
        else:
            path.unlink(missing_ok=True)

    def close(self, index):
        self.tabs.setCurrentIndex(index)
        self.w.console.halt()
        if not self.w.confirm():
            return
        if len(self.docs) == 1:
            self.new()
        self.tabs.blockSignals(True)
        doc = self.docs.pop(index)
        self.tabs.removeTab(index)
        self.tabs.blockSignals(False)
        self.index = -1
        self.switch(self.tabs.currentIndex())
        self.w.guard(lambda: doc["backup"].unlink(missing_ok=True))

    def finish(self):
        self.w.console.halt()
        if not self.w.confirm():
            return False
        for i, doc in enumerate(self.docs):
            if i != self.index and doc["raw"] != doc["saved"]:
                self.tabs.setCurrentIndex(i)
                if not self.w.confirm():
                    return False
        self.timer.stop()
        for doc in self.docs:
            self.w.guard(lambda d=doc: d["backup"].unlink(missing_ok=True))
        return True

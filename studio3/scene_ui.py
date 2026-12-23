"""Menu Scena: przesuwanie obiektów myszą, grupy, szablony stanowisk, skala STL i okno przekroju."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from host.simulation.assembly import assembly
from host.simulation.workbench import record

from .actions import Edit
from .arrange import local_frame, members, move, on_level, regroup, settle, snap, ungroup
from .projects import blank, dump
from .screens import Dialog
from .stations import SUFFIX, Station, built_in, find, read, save
from .stl_scale import check

GRID = 5.0  # mm przy przeciąganiu z klawiszem Shift
FINE = 1.0


class Arranger:
    """Edycja obiektów sceny. Każda zmiana to jeden wpis historii."""

    def __init__(self, w):
        self.w = w
        self.held = None
        add, menu = w.commands.add, w.commands.menu("Scena")
        self.mouse = add("scene.drag", "Przesuwaj obiekty myszą", None, menu, checked=False)
        add("scene.objects", "Obiekty i grupy…", self.open, menu)
        self.templates = menu.addMenu("Szablony stanowisk")
        for station in built_in(w.cfg):
            action = add(
                f"station.{station.name}", station.name, lambda n=station.name: self.load(find(n, w.cfg)), self.templates
            )
            action.setToolTip(station.note)
        self.templates.addSeparator()
        add("station.open", "Wczytaj z pliku…", self.pick_file, self.templates)
        add("station.save", "Zapisz bieżące stanowisko…", self.store, self.templates)
        add("scene.scale", "Sprawdź skalę STL…", self.scale, menu)

    def put(self, objects):
        w = self.w
        w.motion.clear()
        w.objects = list(objects)
        w.refresh.start()

    def change(self, objects, before=None):
        before = list(self.w.objects if before is None else before)
        self.w.stop()
        if list(objects) != before:
            self.w.history.push(Edit(self.put, before, list(objects)))

    # Mysz

    def grab(self, pos):
        """Chwyta obiekt pod kursorem. False zostawia mysz kamerze."""
        w = self.w
        self.held = None
        if not self.mouse.isChecked() or w.cad.explode.isChecked() or not w.objects:
            return False
        w.stop()
        if w.motion.job or w.motion.review:
            w.failed.emit("Wyczyść podgląd planu, aby przesuwać obiekty")
            return False
        found = w.cad.hit(pos)
        if not found or not (found[0] or "").startswith("Obiekt "):
            return False
        index = int(found[0].split()[1]) - 1
        w.cad.selected = found[0]
        item = w.objects[index]
        self.held = list(w.objects), index, found[1], (item.x - found[1][0], item.y - found[1][1])
        w.refresh.start()
        return True

    def drag(self, pos, grid=False):
        before, index, point, offset = self.held
        line = self.w.cad.ray(pos)
        at = on_level(*line, point[2]) if line else None
        if at is None:
            return
        step = GRID if grid else FINE
        item = before[index]
        dx, dy = snap(at[0] + offset[0], step) - item.x, snap(at[1] + offset[1], step) - item.y
        moved = members(before, index)
        try:
            self.w.objects = settle(move(before, moved, dx, dy), moved)
        except ValueError:
            return  # poza zakresem ±1000 mm obiekt zostaje na granicy
        if not self.w.refresh.isActive():
            self.w.refresh.start()

    def drop(self):
        if self.held:
            before, self.held = self.held[0], None
            self.change(self.w.objects, before)

    # Okna i pliki

    def open(self):
        self.w.enter()
        Objects(self.w).show()

    def load(self, station):
        """Otwiera stanowisko w nowej karcie, więc bieżący projekt zostaje."""
        data = blank(self.w.cfg, self.w.delay)
        data["objects"] = [record(o) for o in station.objects]
        if station.pose is not None:
            data["pose"] = list(station.pose)
        data.update(self.w.tooling.state())
        self.w.projects.add(dump(data), station.name)
        self.w.statusBar().showMessage(station.note or station.name, 8000)

    def pick_file(self):
        path = QFileDialog.getOpenFileName(self.w, "Szablon stanowiska", "", f"Stanowisko (*{SUFFIX} *.json)")[0]
        if path:
            self.load(read(path, self.w.cfg))

    def store(self):
        name, ok = QInputDialog.getText(self.w, "Szablon stanowiska", "Nazwa")
        if not ok:
            return
        station = Station(name.strip(), objects=tuple(self.w.objects), pose=tuple(self.w.q))
        path = QFileDialog.getSaveFileName(self.w, "Szablon stanowiska", "stanowisko" + SUFFIX, f"*{SUFFIX}")[0]
        if path:
            save(path if path.endswith(".json") else path + SUFFIX, station)

    def scale(self):
        paths = QFileDialog.getOpenFileNames(self.w, "Kontrola skali", "", "STL (*.stl)")[0]
        if not paths:
            return
        rows = [check(p) for p in paths]
        text = "\n".join(r.text() for r in rows)
        show = QMessageBox.information if all(r.ok for r in rows) else QMessageBox.warning
        show(self.w, "Kontrola skali STL", text + "\n\nPliki nie zostały zmienione.")


def number(low, high, value=0.0, suffix=" mm"):
    s = QDoubleSpinBox()
    s.setRange(low, high)
    s.setDecimals(1)
    s.setValue(value)
    s.setSuffix(suffix)
    return s


class Objects(Dialog):
    """Lista obiektów. Zmiana dotyczy zaznaczonych wierszy razem z ich grupami."""

    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.setWindowTitle("Studio   /   Obiekty i grupy")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(640, 460)
        box = QVBoxLayout(self)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Obiekt", "X [mm]", "Y [mm]", "Z [mm]", "Kąt [°]", "Grupa"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setMinimumHeight(140)
        box.addWidget(self.table)
        line = QHBoxLayout()
        self.dx, self.dy = number(-1000, 1000), number(-1000, 1000)
        self.turn = number(-180, 180, suffix="°")
        for title, field in (("ΔX", self.dx), ("ΔY", self.dy), ("Obrót", self.turn)):
            line.addWidget(QLabel(title))
            line.addWidget(field, 1)
        box.addLayout(line)
        grid = QGridLayout()
        box.addLayout(grid)
        for i, (title, fn) in enumerate(
            [
                ("Przesuń i obróć", self.shift),
                ("Postaw na stole", lambda: self.apply(settle(w.objects, self.rows()))),
                ("Usuń", self.remove),
                ("Grupuj", lambda: self.apply(regroup(w.objects, self.chosen()))),
                ("Rozgrupuj", lambda: self.apply(ungroup(w.objects, self.chosen()))),
                ("Zamknij", self.close),
            ]
        ):
            b = QPushButton(title)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, f=fn: w.guard(f))
            grid.addWidget(b, i // 3, i % 3)
        w.history.indexChanged.connect(self.fill)
        w.projects.tabs.currentChanged.connect(self.fill)
        self.fill()
        self.table.itemSelectionChanged.connect(self.mark)

    def chosen(self):
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        if not rows:
            raise ValueError("Zaznacz obiekt na liście.")
        return rows

    def rows(self):
        return sorted({j for i in self.chosen() for j in members(self.w.objects, i)})

    def mark(self):
        rows = self.table.selectionModel().selectedRows()
        if len(rows) == 1:
            self.w.cad.selected = f"Obiekt {rows[0].row() + 1}"
            self.w.refresh.start()

    def fill(self, *_):
        keep = {i.row() for i in self.table.selectionModel().selectedRows()}
        self.table.blockSignals(True)
        self.table.setSelectionMode(QAbstractItemView.MultiSelection)
        self.table.setRowCount(len(self.w.objects))
        for i, o in enumerate(self.w.objects):
            cells = [f"{i + 1}. {o.kind}", *(f"{v:.1f}" for v in (o.x, o.y, o.z, o.yaw)), str(o.group or "–")]
            for j, text in enumerate(cells):
                self.table.setItem(i, j, QTableWidgetItem(text))
        self.table.clearSelection()
        for i in keep:
            if i < len(self.w.objects):
                self.table.selectRow(i)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.blockSignals(False)

    def apply(self, objects):
        self.w.arranger.change(objects)
        self.fill()

    def shift(self):
        rows = self.rows()
        moved = move(self.w.objects, rows, self.dx.value(), self.dy.value(), self.turn.value())
        self.apply(settle(moved, rows))

    def remove(self):
        rows = set(self.chosen())
        self.table.clearSelection()
        self.apply([o for i, o in enumerate(self.w.objects) if i not in rows])


class Section(Dialog):
    """Przekrój zmieniany na żywo."""

    def __init__(self, cad):
        super().__init__(cad.w)
        self.cad = cad
        self.setWindowTitle("Studio   /   Przekrój")
        self.setAttribute(Qt.WA_DeleteOnClose)
        box = QGridLayout(self)
        self.axis = QComboBox()
        self.axis.addItems(["X", "Y", "Z"])
        self.side = QCheckBox("Zachowaj drugą stronę")
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(-450, 600)
        self.slider.setMinimumWidth(260)
        self.value = number(-450, 600)
        self.label = QLabel("Zakreskowana powierzchnia to przecięty materiał.")
        self.label.setWordWrap(True)
        middle = QPushButton("Przez środek zaznaczonej części")
        middle.clicked.connect(self.center)
        clear = QPushButton("Usuń przekrój")
        clear.clicked.connect(self.clear)
        box.addWidget(QLabel("Oś"), 0, 0)
        box.addWidget(self.axis, 0, 1)
        box.addWidget(self.side, 0, 2)
        box.addWidget(self.slider, 1, 0, 1, 2)
        box.addWidget(self.value, 1, 2)
        box.addWidget(self.label, 2, 0, 1, 3)
        box.addWidget(middle, 3, 0, 1, 2)
        box.addWidget(clear, 3, 2)
        found = [i for i in range(3) if cad.section[i]]
        if found:
            sign = cad.section[found[0]]
            self.axis.setCurrentIndex(found[0])
            self.side.setChecked(sign < 0)
            self.value.setValue(-cad.section[3] / sign)
        self.slider.setValue(round(self.value.value()))
        self.slider.valueChanged.connect(self.value.setValue)
        self.value.valueChanged.connect(self.show_value)
        self.axis.currentIndexChanged.connect(self.update_cut)
        self.side.toggled.connect(self.update_cut)
        self.update_cut()

    def show_value(self, value):
        self.slider.blockSignals(True)
        self.slider.setValue(round(value))
        self.slider.blockSignals(False)
        self.update_cut()

    def update_cut(self, *_):
        self.cad.cut(self.axis.currentIndex(), self.value.value(), not self.side.isChecked())

    def center(self):
        w = self.cad.w
        found = local_frame(self.cad.selected, assembly(w.q, w.cfg)[0], w.motion.objects)
        if found is None:
            w.failed.emit("Kliknij najpierw część ramienia albo obiekt")
            return
        self.value.setValue(float(found[0][self.axis.currentIndex()]))

    def clear(self):
        self.cad.unclip()
        self.close()

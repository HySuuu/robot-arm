"""Menu Programowanie: graficzny edytor programu z bloków. Steruje wyłącznie symulatorem."""

import json
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPainterPath, QPen, QShortcut, QUndoStack
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsView,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .actions import Edit
from .debug_ui import Panel
from .export import write
from .flow import (
    AXES,
    AXIS,
    CALL,
    CLIP,
    MAIN,
    OPS,
    RELATION,
    RELATIONS,
    SENSORS,
    UNIT,
    FlowError,
    Function,
    Program,
    Sensors,
    call_args,
    check,
    check_name,
    dumps,
    from_data,
    from_rows,
    loads,
    run,
    to_data,
)
from .screens import Dialog
from .style import alarm

W, H = 190.0, 56.0
REACH = 14.0  # px sceny od środka złącza
COLORS = {
    "start": "#4a5568",
    "ruch": "#135c78",
    "dane": "#70418c",
    "sterowanie": "#865118",
    "podprogram": "#195f52",
}
PORTS = {"next": 0, "other": 1}


class Flow:
    """Program graficzny projektu razem z przebiegami czujników i historią zmian."""

    def __init__(self, w):
        self.w = w
        self.program, self.sensors = Program(), Sensors()
        self.history = QUndoStack(w)
        self.history.setUndoLimit(120)
        self.editor = None
        w.commands.add("flow.open", "Edytor graficzny…", self.open, w.commands.menu("Programowanie"))

    def open(self):
        self.w.enter()
        if self.editor is None:
            self.editor = Editor(self)
        self.editor.show()
        self.editor.raise_()
        self.editor.activateWindow()

    def data(self):
        tracks = {name: [list(row) for row in rows] for name, rows in self.sensors.tracks.items()}
        return dict(program=to_data(self.program), sensors=tracks)

    def state(self):
        """Pole projektu. Pusty program nie zmienia formatu pliku."""
        return {} if self.program.empty and not self.sensors.tracks else {"flow": self.data()}

    def restore(self, data):
        self.history.clear()
        self.put(json.dumps(data) if data else "")

    def put(self, raw):
        data = json.loads(raw) if raw else None
        self.program = from_data(data["program"]) if data else Program()
        self.sensors = Sensors(data["sensors"]) if data else Sensors()
        if self.editor is not None:
            self.editor.refresh()

    def edit(self, change):
        """Wykonuje zmianę jako jeden wpis historii. Nieudana zmiana niczego nie zostawia."""
        before = json.dumps(self.data())
        try:
            change()
            after = json.dumps(self.data())
            from_data(json.loads(after)["program"])
        except (ValueError, KeyError):
            self.put(before)
            raise
        if after != before:
            self.history.push(Edit(self.put, before, after))


class BlockItem(QGraphicsItem):
    def __init__(self, block, problems, dead):
        super().__init__()
        self.block, self.problems, self.dead = block, problems, dead
        self.setPos(block.x, block.y)
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable | QGraphicsItem.ItemSendsGeometryChanges)
        self.setToolTip("\n".join(problems) or f"{block.op}  {block.text()}")

    def boundingRect(self):
        return QRectF(-REACH, -REACH, W + 2 * REACH + 30, H + 2 * REACH + 8)

    def shape(self):
        path = QPainterPath()
        path.addRect(0, 0, W, H)
        return path

    def port(self, name):
        """Miejsce, z którego wychodzi połączenie."""
        return self.pos() + (QPointF(W, H / 2) if name == "other" else QPointF(W / 2, H))

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged and self.scene():
            self.scene().route()
        return super().itemChange(change, value)

    def paint(self, p, option, widget=None):
        b, spec = self.block, OPS[self.block.op]
        dark = self.scene().dark
        ink = QColor("#ebf2fa" if dark else "#182638")
        p.setRenderHint(QPainter.Antialiasing)
        color = QColor(COLORS[spec.group])
        active, stop = self.scene().active == b.id, b.id in self.scene().stops
        pen = QPen(ink if self.isSelected() else color.lighter(150), 3 if self.isSelected() else 1)
        if self.problems:
            pen = QPen(QColor(alarm(dark)), 3)
        elif self.dead:
            pen = QPen(QColor("#8ea3ba"), 2, Qt.DashLine)
            color = QColor("#4a5568")
        if active:
            pen = QPen(QColor("#ffbc60" if dark else "#b35c00"), 4)
        p.setPen(pen)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(0, 0, W, H), 7, 7)
        p.setPen(QColor("white"))
        font = QFont(p.font())
        font.setPixelSize(13)
        font.setBold(True)
        p.setFont(font)
        mark = "  •  błąd" if self.problems else "  •  nieużywany" if self.dead else ""
        p.drawText(QRectF(10, 6, W - 60, 20), Qt.AlignVCenter, b.op + mark)
        font.setBold(False)
        p.setFont(font)
        p.drawText(QRectF(W - 64, 6, 54, 20), Qt.AlignVCenter | Qt.AlignRight,
                   ("■ " if stop else "") + ("▶ " if active else "") + str(b.id))  # fmt: skip
        text = p.fontMetrics().elidedText(b.text(), Qt.ElideRight, int(W - 20))
        p.drawText(QRectF(10, 28, W - 20, 22), Qt.AlignVCenter, text)
        p.setPen(QPen(ink, 1))
        p.setBrush(QColor("#50dbc5" if dark else "#006b65"))
        for name, label in zip(PORTS, spec.ports):
            at = self.port(name) - self.pos()
            p.drawEllipse(at, 5, 5)
            if len(spec.ports) == 2:
                p.drawText(at + (QPointF(8, 14) if name == "next" else QPointF(8, -4)), label)


class Diagram(QGraphicsScene):
    """Bloki jednego podprogramu i strzałki między nimi."""

    def __init__(self, parent):
        super().__init__(parent)
        self.dark = True
        self.active, self.stops = None, set()
        self.items_by_id, self.wires = {}, {}

    def mark(self, active, stops, name):
        """Wyróżnia bieżący blok i punkty przerwania podprogramu name."""
        self.active = active[1] if active and active[0] == name else None
        self.stops = {block for function, block in stops if function == name}
        self.update()

    def fill(self, function, problems, dark):
        self.blockSignals(True)
        self.clear()
        self.dark = dark
        self.setBackgroundBrush(QColor("#111923" if dark else "#edf2f7"))
        self.items_by_id, self.wires = {}, {}
        errors = {}
        for p in problems:
            if p.level == "błąd":
                errors.setdefault(p.block, []).append(p.text)
        dead = {p.block for p in problems if p.text == "blok nigdy się nie wykona"}
        for b in function.blocks.values():
            item = BlockItem(b, errors.get(b.id, []), b.id in dead)
            self.items_by_id[b.id] = item
            self.addItem(item)
        pen = QPen(QColor("#acbfd4" if dark else "#526578"), 2)
        for b in function.blocks.values():
            for port in PORTS:
                target = getattr(b, port)
                if target is not None:
                    wire = QGraphicsPathItem()
                    wire.setPen(pen)
                    wire.setZValue(-1)
                    self.addItem(wire)
                    self.wires[b.id, port, target] = wire
        self.route()
        self.setSceneRect(self.itemsBoundingRect().adjusted(-60, -40, 60, 60))
        self.blockSignals(False)

    def route(self):
        for (source, port, target), wire in self.wires.items():
            wire.setPath(curve(self.items_by_id[source], port, self.items_by_id[target]))

    def port_at(self, pos):
        for key, item in self.items_by_id.items():
            for name, _ in zip(PORTS, OPS[item.block.op].ports):
                gap = item.port(name) - pos
                if gap.x() ** 2 + gap.y() ** 2 <= REACH**2:
                    return key, name
        return None

    def block_at(self, pos):
        return next((k for k, i in self.items_by_id.items() if i.sceneBoundingRect().contains(pos)
                     and i.shape().contains(pos - i.pos())), None)  # fmt: skip


def curve(source, port, target):
    """Połączenie w dół wchodzi od góry, a powrót obchodzi blok z boku."""
    a, t = source.port(port), target.pos()
    path = QPainterPath(a)
    if t.y() > a.y():
        end = t + QPointF(W / 2, 0)
        if port == "other":
            path.lineTo(a + QPointF(16, 0))
            path.cubicTo(a + QPointF(50, 0), end - QPointF(0, 34), end)
        else:
            bend = min(40.0, (end.y() - a.y()) / 2)
            path.cubicTo(a + QPointF(0, bend), end - QPointF(0, bend), end)
        tip, side = QPointF(0, -8), QPointF(5, 0)
    else:
        right = source.x() > t.x() or port == "other"
        edge = t.x() + W + 22 if right else min(t.x(), source.x()) - 22
        end = t + QPointF(W if right else 0, H * 0.8)
        low = a if port == "other" else a + QPointF(0, 14)
        path.lineTo(low)
        path.lineTo(edge, low.y())
        path.lineTo(edge, end.y())
        path.lineTo(end)
        tip, side = QPointF(8 if right else -8, 0), QPointF(0, 5)
    path.moveTo(end + tip + side)
    path.lineTo(end)
    path.lineTo(end + tip - side)
    return path


class Canvas(QGraphicsView):
    def __init__(self, editor):
        super().__init__(editor.diagram)
        self.editor = editor
        self.link = None
        self.line = None
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setMinimumSize(320, 300)
        self.setAccessibleName("Diagram programu")

    def mousePressEvent(self, e):
        pos = self.mapToScene(e.position().toPoint())
        if e.button() == Qt.LeftButton and (found := self.scene().port_at(pos)):
            self.link = found
            self.line = self.scene().addLine(0, 0, 0, 0, QPen(QColor("#50dbc5"), 2, Qt.DashLine))
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.link:
            a = self.scene().items_by_id[self.link[0]].port(self.link[1])
            b = self.mapToScene(e.position().toPoint())
            self.line.setLine(a.x(), a.y(), b.x(), b.y())
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.link:
            (key, port), self.link = self.link, None
            self.scene().removeItem(self.line)
            self.line = None
            self.editor.connect_blocks(key, port, self.scene().block_at(self.mapToScene(e.position().toPoint())))
            return
        super().mouseReleaseEvent(e)
        self.editor.moved()

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.zoom(1.15 if e.angleDelta().y() > 0 else 1 / 1.15)
        else:
            super().wheelEvent(e)

    def zoom(self, factor):
        if 0.3 <= self.transform().m11() * factor <= 3:
            self.scale(factor, factor)

    def whole(self):
        self.fitInView(self.scene().itemsBoundingRect().adjusted(-20, -20, 20, 20), Qt.KeepAspectRatio)
        if self.transform().m11() > 1:
            self.resetTransform()


def button(layout, text, fn, *place):
    b = QPushButton(text)
    b.setAutoDefault(False)
    b.clicked.connect(lambda: fn())
    layout.addWidget(b, *place)
    return b


class Editor(Dialog):
    def __init__(self, flow):
        super().__init__(flow.w)
        self.flow, self.w = flow, flow.w
        self.setWindowTitle("Edytor graficzny programu   /   Symulator")
        self.name = MAIN
        self.fields, self.form_key = {}, None
        self.loading = False
        outer = QVBoxLayout(self)
        top = QHBoxLayout()
        outer.addLayout(top)
        self.choice = QComboBox()
        self.choice.setMinimumWidth(150)
        self.choice.setAccessibleName("Podprogram")
        self.choice.textActivated.connect(self.select_function)
        top.addWidget(self.choice)
        button(top, "Cofnij", flow.history.undo)
        button(top, "Ponów", flow.history.redo)
        button(top, "Ułóż", lambda: self.change(lambda: self.function.arrange()))
        button(top, "Pokaż całość", lambda: self.canvas.whole())
        top.addStretch()
        files = QPushButton("Plik")
        files.setAutoDefault(False)
        self.files = QMenu(files)
        self.files.addAction("Wczytaj z pliku…", self.load)
        self.files.addAction("Zapisz do pliku…", self.save)
        self.files.addAction("Zamień listę z okna Bloki i sterowanie", self.take_rows)
        files.setMenu(self.files)
        top.addWidget(files)
        middle = QHBoxLayout()
        outer.addLayout(middle, 1)
        palette = QVBoxLayout()
        palette.setSpacing(3)
        middle.addLayout(palette)
        for op, spec in OPS.items():
            if op != "Start":
                b = button(palette, op, lambda o=op: self.add(o))
                b.setToolTip(", ".join(label for _, label, *_ in spec.fields) or "Bez parametrów")
        palette.addStretch()
        self.diagram = Diagram(self)
        self.diagram.selectionChanged.connect(self.show_form)
        self.canvas = Canvas(self)
        middle.addWidget(self.canvas, 1)
        self.tabs = QTabWidget()
        self.tabs.setFixedWidth(300)
        middle.addWidget(self.tabs)
        self.build_block()
        self.build_function()
        self.build_sensors()
        self.debugger = Panel(self)
        self.tabs.addTab(self.debugger, "Debugger")
        self.tabs.setUsesScrollButtons(True)
        self.bottom = QTabWidget()
        self.bottom.setFixedHeight(150)
        self.problems = QListWidget()
        self.problems.setWordWrap(True)
        self.problems.setAccessibleName("Problemy w programie")
        self.problems.itemClicked.connect(self.reveal)
        self.bottom.addTab(self.problems, "Problemy")
        self.bottom.addTab(self.debugger.variables, "Zmienne")
        self.bottom.addTab(self.debugger.trace, "Ślad")
        outer.addWidget(self.bottom)
        self.status = QLabel()
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        self.start = button(outer, "▶  Uruchom w symulatorze", self.run)
        self.start.setObjectName("primary")
        self.pinned = [button(outer, "■  Stop   /   Esc", self.halt)]
        for key, fn in (
            (QKeySequence.Undo, flow.history.undo),
            (QKeySequence.Redo, flow.history.redo),
            (QKeySequence.Delete, self.remove),
        ):
            QShortcut(key, self, fn)
        self.resize(1060, 680)
        self.refresh()

    # Karty po prawej

    def build_block(self):
        page = QWidget()
        page.setObjectName("panel")
        box = QVBoxLayout(page)
        self.form_box = QVBoxLayout()
        box.addLayout(self.form_box)
        box.addStretch()
        self.remove_button = button(box, "Usuń zaznaczone   /   Delete", self.remove)
        self.tabs.addTab(page, "Blok")

    def build_function(self):
        page = QWidget()
        page.setObjectName("panel")
        grid = QGridLayout(page)
        self.params = QListWidget()
        self.params.setAccessibleName("Parametry podprogramu")
        grid.addWidget(QLabel("Parametry"), 0, 0, 1, 2)
        grid.addWidget(self.params, 1, 0, 1, 2)
        self.param_name = QLineEdit()
        self.param_name.setPlaceholderText("nazwa")
        self.param_type = QComboBox()
        self.param_type.addItems(list(UNIT))
        grid.addWidget(self.param_name, 2, 0)
        grid.addWidget(self.param_type, 2, 1)
        self.function_buttons = [
            button(grid, "Dodaj parametr", self.add_param, 3, 0, 1, 2),
            button(grid, "Usuń parametr", self.drop_param, 4, 0, 1, 2),
            button(grid, "Zmień nazwę…", self.rename_function, 5, 0, 1, 2),
            button(grid, "Usuń podprogram", self.drop_function, 6, 0, 1, 2),
        ]
        button(grid, "Nowy podprogram…", self.new_function, 7, 0, 1, 2)
        self.tabs.addTab(page, "Podprogram")

    def build_sensors(self):
        page = QWidget()
        page.setObjectName("panel")
        box = QVBoxLayout(page)
        note = QLabel("Odczyty na czas próby w symulatorze. Wartość trwa do następnego wpisu.")
        note.setWordWrap(True)
        box.addWidget(note)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Czujnik", "Od [s]", "Wartość"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.table.itemChanged.connect(lambda _: self.store_sensors())
        box.addWidget(self.table)
        self.sensor = QComboBox()
        for name, dim in SENSORS.items():
            if name != "czas":
                self.sensor.addItem(f"{name}  [{UNIT[dim].strip() or '0 lub 1'}]", name)
        box.addWidget(self.sensor)
        button(box, "Dodaj odczyt", self.add_reading)
        button(box, "Usuń odczyt", self.drop_reading)
        self.tabs.addTab(page, "Czujniki")

    # Stan

    @property
    def function(self):
        return self.flow.program.functions[self.name]

    def selected(self):
        return sorted(k for k, item in self.diagram.items_by_id.items() if item.isSelected())

    def select(self, *keys):
        self.diagram.blockSignals(True)
        for k, item in self.diagram.items_by_id.items():
            item.setSelected(k in keys)
        self.diagram.blockSignals(False)
        self.show_form()

    def change(self, fn):
        """Zmiana z historią. Błąd trafia do paska stanu, a program zostaje bez zmian."""
        self.w.stop()
        try:
            self.flow.edit(fn)
        except (ValueError, KeyError) as exc:
            self.status.setText(str(exc))
            return False
        self.status.clear()
        return True

    def refresh(self):
        """Rysuje program od nowa po każdej zmianie, także po cofnięciu i zmianie projektu."""
        functions = self.flow.program.functions
        if self.name not in functions:
            self.name = MAIN
        keep = self.selected()
        self.choice.clear()
        self.choice.addItems(list(functions))
        self.choice.setCurrentText(self.name)
        found = check(self.flow.program, self.w.cfg, self.w.console.clips)
        self.diagram.fill(self.function, [p for p in found if p.function == self.name], self.w.dark)
        self.problems.clear()
        for p in found:
            item = QListWidgetItem(str(p), self.problems)
            item.setData(Qt.UserRole, (p.function, p.block))
        if not found:
            self.problems.addItem("Brak błędów")
        self.start.setEnabled(not self.flow.program.empty and not any(p.level == "błąd" for p in found))
        self.params.clear()
        for key, dim in self.function.params.items():
            self.params.addItem(f"{key}   •   {dim}")
        for item in (*self.function_buttons, self.param_name, self.param_type):
            item.setEnabled(self.name != MAIN)
        self.show_sensors()
        self.debugger.sync()
        self.select(*keep)

    def showEvent(self, e):
        self.refresh()  # nagrania i motyw mogły się zmienić, gdy okno było ukryte
        super().showEvent(e)
        self.canvas.whole()

    def hideEvent(self, e):
        self.halt()
        super().hideEvent(e)

    def done(self, code):
        self.debugger.reset()  # zwalnia fizykę i punkty kontrolne
        super().done(code)

    def reveal(self, item):
        if data := item.data(Qt.UserRole):
            self.go_to(*data)

    def go_to(self, function, block):
        if function in self.flow.program.functions:
            self.select_function(function)
            if block in self.diagram.items_by_id:
                self.select(block)
                self.canvas.centerOn(self.diagram.items_by_id[block])

    # Bloki

    def add(self, op):
        f = self.function
        keys = self.selected()
        if keys:
            after = keys[-1]
        else:
            after, seen = f.start, set()
            while f.blocks[after].next is not None and after not in seen:
                seen.add(after)
                after = f.blocks[after].next
        before = f.blocks[after]
        port = "next"
        if before.other is None and (
            before.op == "Powtórz" or before.op == "Warunek" and before.next is not None
        ):
            port = "other"
        made = []

        def change():
            args = {}
            if op == "Wywołaj":
                names = [n for n in self.flow.program.functions if n not in (MAIN, self.name)]
                if not names:
                    raise ValueError("Najpierw utwórz podprogram")
                args = call_args(self.flow.program, names[0])
            if op == "Nagranie":
                if not self.w.console.clips:
                    raise ValueError("Najpierw nagraj ruch w oknie Bloki i sterowanie")
                args = dict(clip=next(iter(self.w.console.clips)))
            y = before.y + 84
            for b in f.blocks.values():
                if b.y >= y:
                    b.y += 84
            made.append(f.add(op, args, after, port, before.x + (230 if port == "other" else 0), y).id)

        if self.change(change):
            self.select(*made)
            self.canvas.ensureVisible(self.diagram.items_by_id[made[0]])

    def remove(self):
        keys = self.selected()

        def change():
            for key in keys:
                self.function.drop(key)

        if keys:
            self.change(change)

    def connect_blocks(self, key, port, target):
        """target None rozłącza, czyli kończy podprogram w tym miejscu."""

        def change():
            if target is not None and self.function.blocks[target].op == "Start":
                raise ValueError("Do bloku Start nie można wrócić")
            setattr(self.function.blocks[key], port, target)

        self.change(change)

    def moved(self):
        places = {k: (round(i.x()), round(i.y())) for k, i in self.diagram.items_by_id.items()}
        blocks = self.function.blocks
        shifted = {k: p for k, p in places.items() if abs(p[0] - blocks[k].x) >= 1 or abs(p[1] - blocks[k].y) >= 1}

        def change():
            for key, (x, y) in shifted.items():
                self.function.blocks[key].x, self.function.blocks[key].y = x, y

        if shifted:
            self.change(change)

    # Formularz bloku

    def show_form(self):
        keys = self.selected()
        self.remove_button.setEnabled(bool(keys))
        b = self.function.blocks.get(keys[0]) if len(keys) == 1 else None
        clips = tuple(self.w.console.clips)
        names = tuple(n for n in self.flow.program.functions if n not in (MAIN, self.name))
        others = tuple((k, f"{k} • {o.op} {o.text()}") for k, o in self.function.blocks.items() if o.op != "Start")
        key = (self.name, b.id, b.op, tuple(b.args), clips, names, others) if b else (len(keys),)
        # Ten sam blok zachowuje pola, żeby Tab przechodził do następnego.
        if key != self.form_key:
            self.form_key = key
            self.build_form(b, len(keys), clips, names, others)
        if b is None:
            return
        self.loading = True
        for name, item in self.fields.items():
            if name in PORTS:
                item.setCurrentIndex(max(0, item.findData(getattr(b, name))))
            elif isinstance(item, QComboBox):
                item.setCurrentIndex(item.findText(b.args[name]))
            else:
                item.setText(b.args[name])
        self.loading = False

    def build_form(self, b, count, clips, names, others):
        while self.form_box.count():
            old = self.form_box.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        self.fields = {}
        page = QWidget()
        self.form_box.addWidget(page)
        form = QFormLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        if b is None:
            text = "Zaznacz blok, aby zmienić parametry." if not count else f"Zaznaczone bloki: {count}"
            note = QLabel(text + "\n\nNowy blok trafia za zaznaczony. Przeciągnij od kropki do bloku, aby je połączyć.")
            note.setWordWrap(True)
            form.addRow(note)
            return
        form.addRow(QLabel(f"{b.op}   •   blok {b.id}"))
        options = {RELATION: tuple(RELATIONS), AXIS: AXES, CLIP: clips, CALL: names}
        rows = [(key, label, kind) for key, label, kind, _ in OPS[b.op].fields]
        if b.op == "Wywołaj" and b.args["call"] in self.flow.program.functions:
            params = self.flow.program.functions[b.args["call"]].params
            rows += [(k, f"{k} [{dim}]", dim) for k, dim in params.items() if k in b.args]
        for key, label, kind in rows:
            if kind in options:
                item = QComboBox()
                item.addItems(list(options[kind]))
                item.activated.connect(lambda _: self.commit())
            else:
                item = QLineEdit()
                item.editingFinished.connect(self.commit)
            self.fields[key] = item
            form.addRow(label, item)
        for port, label in zip(PORTS, OPS[b.op].ports):
            item = QComboBox()
            item.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            item.addItem("koniec", None)
            for key, text in others:
                item.addItem(text, key)
            item.activated.connect(lambda _: self.commit())
            self.fields[port] = item
            form.addRow(f"→ {label}", item)

    def commit(self):
        """Przenosi pola formularza do programu."""
        keys = self.selected()
        if self.loading or len(keys) != 1 or not self.fields:
            return True

        def change():
            b = self.function.blocks[keys[0]]
            for name, item in self.fields.items():
                if name in PORTS:
                    setattr(b, name, item.currentData())
                elif isinstance(item, QComboBox):
                    if item.currentIndex() >= 0:
                        if name == "call" and item.currentText() != b.args["call"]:
                            b.args = call_args(self.flow.program, item.currentText())
                            return
                        b.args[name] = item.currentText()
                else:
                    b.args[name] = item.text().strip()

        return self.change(change)

    # Podprogramy

    def select_function(self, name):
        if name != self.name:
            self.name = name
            self.select()
            self.refresh()
            self.canvas.whole()

    def new_function(self):
        name, ok = QInputDialog.getText(self, "Nowy podprogram", "Nazwa")
        if ok:
            name = name.strip()

            def change():
                check_name(name, self.flow.program.functions)
                self.flow.program.functions[name] = Function()

            if self.change(change):
                self.select_function(name)

    def rename_function(self):
        old = self.name
        name, ok = QInputDialog.getText(self, "Zmień nazwę", "Nazwa", text=old)
        if ok and name.strip() != old and self.change(lambda: self.flow.program.rename(old, name)):
            self.select_function(name.strip())

    def drop_function(self):
        self.change(lambda: self.flow.program.functions.pop(self.name))

    def add_param(self):
        name = self.param_name.text().strip()
        if name in self.function.params:
            return self.status.setText(f"Parametr {name} już istnieje")
        params = self.function.params | {name: self.param_type.currentText()}
        if self.change(lambda: self.flow.program.set_params(self.name, params)):
            self.param_name.clear()

    def drop_param(self):
        i = self.params.currentRow()
        if i >= 0:
            params = dict(p for k, p in enumerate(self.function.params.items()) if k != i)
            self.change(lambda: self.flow.program.set_params(self.name, params))

    # Czujniki

    def show_sensors(self):
        self.table.blockSignals(True)
        rows = [(name, t, v) for name, track in self.flow.sensors.tracks.items() for t, v in track]
        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for k, value in enumerate(row):
                item = QTableWidgetItem(value if k == 0 else f"{value:g}")
                if k == 0:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(i, k, item)
        self.table.blockSignals(False)

    def store_sensors(self, extra=None, without=None):
        tracks = {}
        rows = [[self.table.item(i, k).text() for k in range(3)] for i in range(self.table.rowCount()) if i != without]
        rows += [extra] if extra else []

        def change():
            for name, t, v in rows:
                tracks.setdefault(name, []).append((t.replace(",", "."), v.replace(",", ".")))
            self.flow.sensors = Sensors(tracks)

        if not self.change(change):
            self.status.setText("Czas i wartość odczytu muszą być liczbami, a czas nie może być ujemny")

    def add_reading(self):
        track = self.flow.sensors.tracks.get(self.sensor.currentData(), [])
        self.store_sensors([self.sensor.currentData(), str(track[-1][0] + 1 if track else 0), "0"])

    def drop_reading(self):
        if self.table.currentRow() >= 0:
            self.store_sensors(without=self.table.currentRow())

    # Pliki

    def load(self):
        path = QFileDialog.getOpenFileName(self, "Program", "", "Program bloków (*.json)")[0]
        if path:
            self.open_file(path)

    def open_file(self, path):
        def change():
            try:
                self.flow.program = loads(Path(path).read_text(encoding="utf-8-sig"))
            except OSError as exc:
                raise ValueError(f"Nie można odczytać pliku: {exc.strerror}") from exc

        if self.change(change):
            self.canvas.whole()

    def save(self):
        self.commit()
        path = QFileDialog.getSaveFileName(self, "Program", "program.json", "Program bloków (*.json)")[0]
        if path:
            path = path if path.lower().endswith(".json") else path + ".json"
            try:
                write(path, [dumps(self.flow.program).encode()])
            except OSError as exc:
                return self.status.setText(f"Nie zapisano: {exc.strerror}")
            self.status.setText(f"Zapisano {Path(path).name}")

    def take_rows(self):
        """Zamienia listę z okna Bloki i sterowanie na program graficzny. Można to cofnąć."""
        if self.change(lambda: setattr(self.flow, "program", from_rows(self.w.console.rows()))):
            self.name = MAIN
            self.refresh()
            self.canvas.whole()

    # Ruch

    def run(self):
        self.halt()
        if not self.commit():
            return
        try:
            self.w.tooling.check()
            frames, trace = run(self.flow.program, self.w.cfg, self.w.q, self.w.console.clips, self.flow.sensors)
            if not frames:
                raise ValueError("Program skończył się bez ruchu")
        except ValueError as exc:
            if isinstance(exc, FlowError) and exc.function:
                self.go_to(exc.function, exc.block)
            return self.status.setText(str(exc))
        spans = [(s.function, s.block, s.frames) for s in trace]
        seconds = self.w.play(frames, self.follow(spans, self.debugger.mark))
        self.activateWindow()
        self.status.setText(
            f"Program • {seconds:.2f} s • instrukcje: {len(trace)}" if seconds else "Sprawdź komunikat Studio"
        )

    def follow(self, spans, end):
        """Wyróżnia blok, którego ruch właśnie widać. Zwraca funkcję dla odtwarzania."""

        def wrap(frames):
            blocks = ((f, b) for f, b, count in spans for _ in range(count))
            last = None
            for frame, at in zip(frames, blocks):
                if at != last:
                    self.diagram.mark(at, self.debugger.breaks, self.name)
                    last = at
                yield frame
            end()

        return wrap

    def halt(self):
        self.w.stop()
        self.debugger.mark()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.halt()
        else:
            super().keyPressEvent(e)

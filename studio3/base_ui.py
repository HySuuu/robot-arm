"""Tabela odchyleń klocków i porównanie pozycji nominalnej ze zmierzoną."""

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QLabel, QTableView, QVBoxLayout

from .alignment import ANGLE_DEG, LIMIT_MM, SPREAD_MM
from .board import Board
from .measurement import Source, picture
from .screens import Dialog
from .style import alarm, icon

COLUMNS = ["Pole", "ID", "ΔX [mm]", "ΔY [mm]", "Przesunięcie [mm]", "Od średniej [mm]", "Obrót [°]"]


ROOT = QModelIndex()


class Deviations(QAbstractTableModel):
    """Jeden wiersz na klocek, na końcu średnia i maksimum."""

    def __init__(self, blocks, parent=None):
        super().__init__(parent)
        self.blocks = list(blocks)

    def rowCount(self, parent=ROOT):
        return 0 if parent.isValid() or not self.blocks else len(self.blocks) + 2

    def columnCount(self, parent=ROOT):
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return COLUMNS[section]
        return None

    @staticmethod
    def values(row):
        return [*row["offset_mm"], row["shift_mm"], row["spread_mm"], row["angle_deg"]]

    def value(self, row, column):
        """Liczba bez zaokrąglenia, dla dwóch ostatnich wierszy z wszystkich klocków."""
        if row < len(self.blocks):
            return self.values(self.blocks[row])[column - 2]
        cells = [self.values(r)[column - 2] for r in self.blocks]
        return sum(cells) / len(cells) if row == len(self.blocks) else max(cells, key=abs)

    def exceeded(self, row, column):
        limit = {4: LIMIT_MM, 5: SPREAD_MM, 6: ANGLE_DEG}.get(column)
        return limit is not None and self.value(row, column) > limit + 1e-6

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        row, column = index.row(), index.column()
        if role == Qt.DisplayRole:
            if column >= 2:
                return f"{self.value(row, column):.1f}".replace(".", ",").replace("-", "−")
            if row >= len(self.blocks):
                return ("Średnia", "Maksimum")[row - len(self.blocks)] if column == 0 else ""
            return str(self.blocks[row]["field" if column == 0 else "id"])
        if role == Qt.TextAlignmentRole and column >= 2:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        if column >= 2 and self.exceeded(row, column):
            if role == Qt.BackgroundRole:
                return QColor("#a32531")
            if role == Qt.ForegroundRole:
                return QColor("white")
            if role == Qt.ToolTipRole:
                return "Poza limitem"
        return None


def caption(measurement):
    o = measurement.origin
    when = measurement.time.replace("T", " ")[:19]
    text = f"Źródło: {o.source.value} • {o.device} • pomiar {when}"
    if o.file_time:
        text += f" • data pliku {o.file_time.replace('T', ' ')[:19]}"
    if measurement.frame_age_s is not None:
        text += f" • klatka sprzed {measurement.frame_age_s:.2f} s".replace(".", ",")
    if measurement.camera_xyz is None:
        text += "\nBez korekty wysokości. Podaj pozycję kamery, aby uwzględnić grubość klocka."
    if o.source is Source.DEMO:
        text += "\nObraz generowany, to nie jest pomiar stanowiska."
    return text


class BaseSheet(Dialog):
    def __init__(self, parent, measurement, mat, dark=True):
        super().__init__(parent)
        self.setWindowTitle("Pomiar podstawy Jengi")
        self.resize(1080, 560)
        root = QVBoxLayout(self)
        head = QHBoxLayout()
        root.addLayout(head)
        self.badge = QLabel()
        self.badge.setPixmap(icon(measurement.origin.source.value, dark).pixmap(32, 32))
        head.addWidget(self.badge)
        self.info = QLabel(caption(measurement))
        self.info.setWordWrap(True)
        head.addWidget(self.info, 1)
        self.verdict = QLabel(
            f"Odrzucony: {measurement.error}" if measurement.error else f"Przyjęty:{measurement.anchor[2:]}" + ("" if measurement.angle_deg else " mm")
        )
        self.verdict.setWordWrap(True)
        self.verdict.setStyleSheet("font-weight:bold;" + (f"color:{alarm(dark)}" if measurement.error else ""))
        root.addWidget(self.verdict)
        body = QHBoxLayout()
        root.addLayout(body, 1)
        self.model = Deviations(measurement.blocks, self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        body.addWidget(self.table, 3)
        self.setting = False
        self.board = Board(self)
        self.board.paint_frame(picture(mat, measurement.blocks, measurement.size))
        body.addWidget(self.board, 2)
        root.addWidget(
            QLabel(
                "Linia przerywana: pozycja nominalna. Linia ciągła: zmierzona, czerwona poza limitem. "
                f"Limity: klocek {LIMIT_MM:g} mm, od średniej {SPREAD_MM:g} mm, obrót {ANGLE_DEG:g}°.".replace("1.5", "1,5")
            )
        )

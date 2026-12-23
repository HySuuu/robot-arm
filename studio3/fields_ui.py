"""Edytor zajętych pól wieży. Zapis tekstowy pozostaje ten sam, np. 1 2 3 5 @ 2 -1."""

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QLabel,
    QLineEdit,
    QTableView,
    QVBoxLayout,
)

from .alignment import reference
from .screens import Dialog

ROOT = QModelIndex()
SIDES = ["Bliżej ramienia / prawo", "Środek", "Dalej / lewo"]


class Fields(QAbstractTableModel):
    """Wiersz na warstwę od dołu, trzy pola w warstwie. Numer pola rośnie od lewej."""

    edited = Signal()

    def __init__(self, layers, parent=None):
        super().__init__(parent)
        self.layers = layers
        self.taken = set()

    def rowCount(self, parent=ROOT):
        return 0 if parent.isValid() else self.layers

    def columnCount(self, parent=ROOT):
        return 0 if parent.isValid() else 3

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        return SIDES[section] if orientation == Qt.Horizontal else f"Warstwa {section + 1}"

    @staticmethod
    def field(index):
        return 3 * index.row() + index.column() + 1

    def flags(self, index):
        if not index.isValid():
            return Qt.NoItemFlags
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        field = self.field(index)
        if role == Qt.DisplayRole:
            return f"Pole {field}"
        if role == Qt.CheckStateRole:
            return Qt.Checked if field in self.taken else Qt.Unchecked
        if role == Qt.ToolTipRole:
            return "Klocki wzdłuż osi X" if index.row() % 2 else "Klocki wzdłuż osi Y"
        return None

    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.CheckStateRole or not index.isValid():
            return False
        field = self.field(index)
        if Qt.CheckState(value) == Qt.Checked:
            # Wyższa warstwa nie leży w powietrzu, więc niższe są pełne.
            self.taken |= {field, *range(1, 3 * index.row() + 1)}
        else:
            self.taken = {f for f in self.taken if f != field and (f - 1) // 3 <= index.row()}
        self.refresh()
        self.edited.emit()
        return True

    def set_fields(self, fields):
        self.taken = {f for f in fields if 1 <= f <= 3 * self.layers}
        self.refresh()

    def refresh(self):
        self.dataChanged.emit(self.index(0, 0), self.index(self.layers - 1, 2), [Qt.CheckStateRole])

    def text(self):
        return " ".join(map(str, sorted(self.taken)))


def numbers(text):
    """Numery pól z zapisu albo None dla auto i błędnego tekstu."""
    try:
        return [int(v) for v in text.partition("@")[0].replace(",", " ").split()]
    except ValueError:
        return None


class FieldEditor(Dialog):
    def __init__(self, parent, layers, text="auto"):
        super().__init__(parent)
        self.setWindowTitle("Wznów wieżę • symulacja")
        self.resize(560, 420)
        root = QVBoxLayout(self)
        self.auto = QCheckBox("Rozpoznaj rozdzielone klocki podstawy z obrazu")
        root.addWidget(self.auto)
        root.addWidget(QLabel(f"Zaznacz wszystkie zajęte pola, także niewidoczne. Zasięg ramienia: {layers} warstw."))
        self.model = Fields(layers, self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        root.addWidget(self.table, 1)
        root.addWidget(QLabel("Zapis pól. Po @ przesunięcie podstawy w mm i opcjonalnie kąt, np. 1 2 3 5 @ 2 -1 1.5°"))
        self.line = QLineEdit(text)
        root.addWidget(self.line)
        self.hint = QLabel()
        root.addWidget(self.hint)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Cancel).setText("Anuluj")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        root.addWidget(self.buttons)
        self.line.textChanged.connect(self.typed)
        self.model.edited.connect(self.ticked)
        self.auto.toggled.connect(self.switched)
        self.typed()

    @property
    def base(self):
        """Część zapisu od znaku @, bez zmian."""
        fields, mark, base = self.line.text().partition("@")
        return f" @{base}" if mark else ""

    def typed(self):
        """Tekst jest źródłem prawdy. Tabela pokazuje jego pola."""
        text = self.line.text()
        found = numbers(text)
        automatic = text.partition("@")[0].strip().lower() == "auto"
        self.auto.blockSignals(True)
        self.auto.setChecked(automatic)
        self.auto.blockSignals(False)
        self.model.set_fields(found or [])
        problem = "" if automatic else self.problem(found)
        if not problem:
            try:
                reference(text)
            except ValueError as exc:
                problem = str(exc)
        self.hint.setText(problem)
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(not problem)

    def problem(self, found):
        last = 3 * self.model.layers
        if not found:
            return "Zaznacz co najmniej jedno pole."
        if len(set(found)) != len(found) or not set(found) <= set(range(1, last + 1)):
            return f"Podaj różne pola od 1 do {last}."
        missing = set(range(1, 3 * ((max(found) - 1) // 3) + 1)) - set(found)
        return f"Uzupełnij niższe warstwy, brakuje pól: {', '.join(map(str, sorted(missing)))}." if missing else ""

    def ticked(self):
        self.line.setText(self.model.text() + self.base)

    def switched(self, on):
        self.line.setText(("auto" if on else self.model.text()) + self.base)

    @classmethod
    def ask(cls, parent, layers, text="auto"):
        dialog = cls(parent, layers, text)
        ok = dialog.exec() == QDialog.Accepted
        text = dialog.line.text()
        dialog.deleteLater()
        return text, ok

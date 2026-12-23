"""Shared monochrome icons, drawn at the active device scale."""

from functools import cache
from pathlib import Path

from PySide6.QtCore import QPointF, Qt, QTemporaryDir
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

FOLDER = QTemporaryDir()
PATHS = {
    "Start": "M3 11L12 3 21 11 M5 10V21H10V15H14V21H19V10",
    "Otwórz": "M3 18V5H9L12 8H20V11 M3 19L6 11H22L19 19Z",
    "Zapisz": "M4 3H17L21 7V21H3V3Z M8 3V9H16V3 M8 21V14H16V21",
    "Cofnij": "M9 5L3 11 9 17 M4 11H14Q21 11 21 19",
    "Ponów": "M15 5L21 11 15 17 M20 11H10Q3 11 3 19",
    "Stop": "M5 5H19V19H5Z",
    "Motyw": "M20 14A9 9 0 0 1 10 3A9 9 0 1 0 20 14Z",
    "kamera": "M3 7H8L10 4H14L16 7H21V20H3Z M12 9A4 4 0 1 0 12 17A4 4 0 1 0 12 9Z",
    "zdjęcie": "M3 4H21V20H3Z M3 17L9 11 13 15 16 12 21 17 M15 8H17",
    "demonstracja": "M3 4H21V17H3Z M8 21H16 M10 8L15 10.5 10 13Z",
    "wpis ręczny": "M4 20L5 15 16 4 20 8 9 19Z M14 6L18 10",
    "Pełny ekran": "M4 9V4H9 M15 4H20V9 M20 15V20H15 M9 20H4V15",
}


def luminance(color):
    values = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in values)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    """Kontrast WCAG 2 od 1 do 21. Tekst wymaga 4,5, a duży tekst i ramki pól 3."""
    low, high = sorted((luminance(a), luminance(b)))
    return (high + 0.05) / (low + 0.05)


def alarm(dark):
    """Kolor tekstu błędu na tle panelu."""
    return "#ff6b75" if dark else "#b3261e"


def icon(title, dark):
    color = "#8be9dc" if dark else "#006b65"
    raw = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[title]}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pix = QPixmap(72, 72)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(raw.encode()).render(painter)
    painter.end()
    return QIcon(pix)


@cache
def arrows(color):
    """Strzałki pól. QSS przyjmuje obrazy tylko z plików, a ramka z QSS wyłącza rysowane przez styl."""
    folder = Path(FOLDER.path())
    paths = []
    for name, points in (("up", [(2, 21), (18, 3), (34, 21)]), ("down", [(2, 3), (18, 21), (34, 3)])):
        image = QImage(36, 24, QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(color))
        painter.drawPolygon([QPointF(*p) for p in points])
        painter.end()
        path = folder / f"{name}-{color[1:]}.png"
        image.save(str(path))
        paths.append(path.as_posix())
    return paths


def stylesheet(dark):
    bg, card, line, ink, muted, accent, hover, edge = (
        ("#111923", "#192534", "#324356", "#ebf2fa", "#acbfd4", "#50dbc5", "#26394e", "#7089a3")
        if dark
        else ("#edf2f7", "#ffffff", "#cbd7e0", "#182638", "#526578", "#006b65", "#d8e9f1", "#6d7f92")
    )
    up, down = arrows(muted)
    return f"""
 QMainWindow, QStackedWidget, QWidget#home {{background:{bg};color:{ink}}}
 QToolBar,QMenuBar,QMenu,QStatusBar,QDockWidget,QScrollArea,QWidget#panel {{background:{card};color:{ink};border:none}}
 QLabel,QCheckBox,QRadioButton,QGroupBox {{color:{ink}}}
 QCheckBox::indicator,QTableView::indicator {{width:13px;height:13px;border:1px solid {muted};border-radius:3px;background:{bg}}}
 QCheckBox::indicator:hover,QCheckBox::indicator:focus {{border-color:{accent}}}
 QCheckBox::indicator:checked,QTableView::indicator:checked {{background:{accent};border-color:{accent}}}
 QCheckBox::indicator:disabled {{border:1px dashed {muted};background:{card}}}
 QCheckBox::indicator:checked:disabled {{background:{muted};border:1px solid {muted}}}
 QCheckBox:disabled {{color:{muted}}}
 QLineEdit,QPlainTextEdit,QTextEdit,QComboBox,QSpinBox,QDoubleSpinBox {{background:{bg};color:{ink};border:1px solid {edge};border-radius:4px;padding:3px 6px}}
 QSpinBox,QDoubleSpinBox {{padding-right:20px}}
 QSpinBox::up-button,QDoubleSpinBox::up-button {{subcontrol-origin:border;subcontrol-position:top right;width:18px;margin:1px 1px 0 0;border:none;border-top-right-radius:3px;background:{card}}}
 QSpinBox::down-button,QDoubleSpinBox::down-button {{subcontrol-origin:border;subcontrol-position:bottom right;width:18px;margin:0 1px 1px 0;border:none;border-bottom-right-radius:3px;background:{card}}}
 QSpinBox::up-button:hover,QSpinBox::down-button:hover,QDoubleSpinBox::up-button:hover,QDoubleSpinBox::down-button:hover {{background:{hover}}}
 QComboBox::drop-down {{width:20px;border:none}}
 QSpinBox::up-arrow,QDoubleSpinBox::up-arrow {{image:url("{up}");width:9px;height:6px}}
 QSpinBox::down-arrow,QDoubleSpinBox::down-arrow,QComboBox::down-arrow {{image:url("{down}");width:9px;height:6px}}
 QMenuBar::item,QMenu::item {{color:{ink};background:transparent}}
 QMenuBar::item:selected {{background:{hover};color:{ink}}}
 QToolBar {{spacing:4px;padding:5px;border-bottom:1px solid {line}}}
 QToolButton,QPushButton {{padding:7px 9px;border-radius:5px;color:{ink};background:{card};border:1px solid {edge}}}
 QToolButton {{border:none}}
 QToolButton:hover,QPushButton:hover,QMenu::item:selected {{background:{hover};color:{ink}}}
 QMenu::item:disabled,QToolButton:disabled,QPushButton:disabled {{color:{muted}}}
 QPushButton#primary {{background:#08776e;color:white;font-weight:600;border:1px solid #129d8c}}
 QPushButton#primary:hover {{background:#087f75}}
 QPushButton:focus {{border:1px solid {accent}}}
 QLabel#kicker {{color:{accent};font-weight:700;letter-spacing:2px}}
 QLabel#heading {{color:{ink};font-size:26pt;font-weight:700}}
 QLabel#muted {{color:{muted};padding:4px 0}}
 QDockWidget::title {{background:{card};color:{accent};padding:9px;font-weight:600;border-bottom:1px solid {line}}}
 QMainWindow::separator {{background:{bg};width:5px;height:5px}}
 QMainWindow::separator:hover {{background:{accent}}}
 QSlider::groove:horizontal {{background:{edge};height:4px;border-radius:2px}}
 QSlider::sub-page:horizontal {{background:{accent};border-radius:2px}}
 QSlider::handle:horizontal {{background:{accent};width:14px;margin:-5px 0;border-radius:7px}}
 QSlider {{min-height:22px}}
 QListWidget {{background:{bg};color:{ink};border:1px solid {line};border-radius:6px}}
 QListWidget::item {{padding:6px}}
 QListWidget::item:selected {{color:white;background:#08776e}}
 """

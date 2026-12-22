"""Shared monochrome icons, drawn at the active device scale."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "Start": "M3 11L12 3 21 11 M5 10V21H10V15H14V21H19V10",
    "Otwórz": "M3 18V5H9L12 8H20V11 M3 19L6 11H22L19 19Z",
    "Zapisz": "M4 3H17L21 7V21H3V3Z M8 3V9H16V3 M8 21V14H16V21",
    "Cofnij": "M9 5L3 11 9 17 M4 11H14Q21 11 21 19",
    "Ponów": "M15 5L21 11 15 17 M20 11H10Q3 11 3 19",
    "Stop": "M5 5H19V19H5Z",
    "Motyw": "M20 14A9 9 0 0 1 10 3A9 9 0 1 0 20 14Z",
    "Pełny ekran": "M4 9V4H9 M15 4H20V9 M20 15V20H15 M9 20H4V15",
}


def icon(title, dark):
    color = "#8be9dc" if dark else "#006b65"
    raw = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[title]}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pix = QPixmap(72, 72)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(raw.encode()).render(painter)
    painter.end()
    return QIcon(pix)


def stylesheet(dark):
    bg, card, line, ink, muted, accent, hover = (
        ("#111923", "#192534", "#324356", "#ebf2fa", "#acbfd4", "#50dbc5", "#26394e")
        if dark
        else ("#edf2f7", "#ffffff", "#cbd7e0", "#182638", "#526578", "#006b65", "#d8e9f1")
    )
    return f"""
 QMainWindow, QStackedWidget, QWidget#home {{background:{bg};color:{ink}}}
 QToolBar,QMenuBar,QMenu,QStatusBar,QDockWidget,QScrollArea,QWidget#panel {{background:{card};color:{ink};border:none}}
 QLabel,QCheckBox,QRadioButton,QGroupBox {{color:{ink}}}
 QLineEdit,QPlainTextEdit,QTextEdit,QComboBox,QSpinBox,QDoubleSpinBox {{background:{bg};color:{ink};border:1px solid {line};border-radius:4px;padding:3px 6px}}
 QMenuBar::item,QMenu::item {{color:{ink};background:transparent}}
 QMenuBar::item:selected {{background:{hover};color:{ink}}}
 QToolBar {{spacing:4px;padding:5px;border-bottom:1px solid {line}}}
 QToolButton,QPushButton {{padding:7px 9px;border-radius:5px;color:{ink};background:{card};border:1px solid {line}}}
 QToolButton {{border:none}}
 QToolButton:hover,QPushButton:hover,QMenu::item:selected {{background:{hover};color:{ink}}}
 QMenu::item:disabled,QToolButton:disabled,QPushButton:disabled {{color:{muted}}}
 QPushButton#primary {{background:#08776e;color:white;font-weight:600;border:1px solid #129d8c}}
 QPushButton#primary:hover {{background:#0b9084}}
 QPushButton:focus {{border:1px solid {accent}}}
 QLabel#kicker {{color:{accent};font-weight:700;letter-spacing:2px}}
 QLabel#heading {{color:{ink};font-size:26pt;font-weight:700}}
 QLabel#muted {{color:{muted};padding:4px 0}}
 QDockWidget::title {{background:{card};color:{accent};padding:9px;font-weight:600;border-bottom:1px solid {line}}}
 QMainWindow::separator {{background:{bg};width:5px;height:5px}}
 QMainWindow::separator:hover {{background:{accent}}}
 QSlider::groove:horizontal {{background:{line};height:4px;border-radius:2px}}
 QSlider::sub-page:horizontal {{background:{accent};border-radius:2px}}
 QSlider::handle:horizontal {{background:{accent};width:14px;margin:-5px 0;border-radius:7px}}
 QSlider {{min-height:22px}}
 QListWidget {{background:{bg};color:{ink};border:1px solid {line};border-radius:6px}}
 QListWidget::item {{padding:6px;color:{ink}}}
 QListWidget::item:selected {{color:white;background:#08776e}}
 """

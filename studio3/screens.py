"""Okna w granicach ekranu: rozmiar, położenie i zawartość przewijana na małych monitorach."""

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtWidgets import QApplication, QDialog, QFrame, QScrollArea, QStyle, QVBoxLayout, QWidget

GRIP = 120  # tyle paska tytułu musi być widoczne, aby okno dało się złapać
EDGE = 8


def signature(screens):
    """Opis zestawu monitorów: położenie, rozmiar i skala. Kolejność podłączenia nie ma znaczenia."""
    rows = []
    for s in screens:
        g = s.geometry()
        rows.append(f"{g.width()}x{g.height()}{g.x():+d}{g.y():+d}@{round(s.devicePixelRatio() * 100)}")
    return " ".join(sorted(rows))


def nearest(rect, areas):
    """Obszar z największą częścią okna, a gdy żaden jej nie ma, najbliższy."""

    def rank(area):
        shared = area.intersected(rect)
        gap = area.center() - rect.center()
        return -max(0, shared.width()) * max(0, shared.height()), gap.x() ** 2 + gap.y() ** 2

    return min(areas, key=rank)


def fit(rect, areas, title=32, strict=False):
    """Położenie wnętrza okna na jednym z obszarów. title to wysokość paska tytułu nad oknem.

    Okno, które można złapać i które mieści się rozmiarem, zostaje na miejscu. strict wymaga całego okna.
    """
    area = nearest(rect, areas)
    room = QSize(area.width() - 2 * EDGE, area.height() - title - EDGE)
    fits = rect.width() <= area.width() and rect.height() + title <= area.height()
    if fits:
        bar = QRect(rect.x(), rect.y() - title, rect.width(), title)
        seen = [a.intersected(bar) for a in areas]
        reachable = any(s.height() == title and s.width() >= min(GRIP, rect.width()) for s in seen)
        if reachable and not strict or area.contains(bar.united(rect)):
            return QRect(rect)
    size = rect.size() if fits else rect.size().boundedTo(room)
    x = min(max(rect.x(), area.x()), area.x() + area.width() - size.width())
    y = min(max(rect.y(), area.y() + title), area.y() + area.height() - size.height())
    return QRect(x, y, size.width(), size.height())


def areas():
    return [s.availableGeometry() for s in QApplication.screens()]


def title(widget):
    """Wysokość paska tytułu. Przed pokazaniem okna system jeszcze jej nie podaje."""
    frame = widget.geometry().y() - widget.frameGeometry().y()
    return frame if frame > 0 else widget.style().pixelMetric(QStyle.PM_TitleBarHeight) + EDGE


def rescue(widget, strict=False):
    """Przesuwa okno na ekran. Zwraca True, gdy trzeba było je zmienić."""
    if widget.isFullScreen() or widget.isMaximized():
        return False
    now = widget.geometry()
    new = fit(now, areas(), title(widget), strict)
    if new != now:
        widget.setGeometry(new)
    return new != now


def scrollable(dialog, pinned=()):
    """Przenosi zawartość okna do obszaru przewijania. Widżety i połączenia zostają te same.

    pinned zostają pod nim, zawsze widoczne.
    """
    page = QWidget()
    page.setObjectName("panel")
    page.setLayout(dialog.layout())
    area = QScrollArea()
    area.setObjectName("overflow")
    area.setFrameShape(QFrame.NoFrame)
    area.setWidgetResizable(True)
    area.setWidget(page)
    box = QVBoxLayout(dialog)
    box.setContentsMargins(0, 0, 0, 0)
    box.addWidget(area)
    for item in pinned:
        page.layout().removeWidget(item)
        box.addWidget(item)
    dialog.setMinimumSize(0, 0)


class Dialog(QDialog):
    """Okno pomocnicze, które zawsze mieści się na ekranie."""

    pinned = ()  # np. Stop, którego nie wolno schować pod przewijaniem

    def setVisible(self, visible):
        if visible and not self.isVisible():
            self.settle()
        super().setVisible(visible)

    def settle(self):
        """Przed pokazaniem: zawartość wyższa niż ekran dostaje przewijanie, a zbyt małe okno rośnie."""
        box = self.layout()
        if box is None or self.findChild(QScrollArea, "overflow", Qt.FindDirectChildrenOnly):
            return
        for item in (self, *self.findChildren(QWidget)):
            item.ensurePolished()  # styl zmienia rozmiary przycisków
        area = nearest(self.geometry(), areas())
        need = self.minimumSizeHint().expandedTo(self.minimumSize())
        if box.hasHeightForWidth():  # zawijane podpisy wymagają wysokości zależnej od szerokości
            width = min(max(self.width(), need.width()), area.width() - 2 * EDGE)
            need.setHeight(max(need.height(), box.minimumHeightForWidth(width)))
        if need.width() > area.width() or need.height() + title(self) > area.height():
            size = self.size()
            if not self.testAttribute(Qt.WA_Resized):
                size = need + QSize(24, 0)  # miejsce na pasek przewijania
            scrollable(self, self.pinned)
            self.resize(size)
        else:
            size = self.size() if self.testAttribute(Qt.WA_Resized) else self.sizeHint()
            self.resize(size.expandedTo(need))

    def showEvent(self, event):
        if not event.spontaneous():
            rescue(self, strict=True)
        super().showEvent(event)


def sharp(pixmap, widget):
    """Skaluje obraz do widżetu w pikselach ekranu, a nie logicznych, więc jest ostry przy 125–200%."""
    ratio = widget.devicePixelRatioF()
    result = pixmap.scaled(widget.size() * ratio, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    result.setDevicePixelRatio(ratio)
    return result

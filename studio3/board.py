"""Podgląd obrazu wspólny dla okien wizji, pomiaru, wieży i pokazu."""

from time import perf_counter_ns

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QLabel

from .screens import sharp


class Board(QLabel):
    def __init__(self, parent):
        super().__init__("Wybierz kamerę, zdjęcie albo demonstrację.")
        self.owner = parent
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(True)
        self.setMinimumSize(310, 380)
        self.setSizePolicy(self.sizePolicy().Policy.Ignored, self.sizePolicy().Policy.Ignored)
        self.setStyleSheet("background:#0d1722;color:#bceae5;border-radius:6px")
        self.original = None
        self.painted = None  # wywoływane raz po narysowaniu klatki

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.painted is not None:
            done, self.painted = self.painted, None
            done(perf_counter_ns())

    def paint_frame(self, img):
        self.original = QPixmap.fromImage(
            QImage(img.data, img.shape[1], img.shape[0], img.strides[0], QImage.Format_BGR888)
        )
        self.fit()

    def fit(self):
        if self.original is not None:
            self.setPixmap(sharp(self.original, self))

    def resizeEvent(self, event):
        self.fit()

    def mousePressEvent(self, event):
        if self.original is None or not self.owner.setting or event.button() != Qt.LeftButton:
            return
        size = self.pixmap().size()
        x = (event.position().x() - (self.width() - size.width()) / 2) / size.width()
        y = (event.position().y() - (self.height() - size.height()) / 2) / size.height()
        if 0 <= x <= 1 and 0 <= y <= 1:
            self.owner.corner(x * self.original.width(), y * self.original.height())

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPainter, QPixmap
from PyQt5.QtWidgets import QWidget


class ChartView(QWidget):
    def __init__(self):
        super().__init__()
        self.pixmap = QPixmap()

    def paintEvent(self, event):
        if self.pixmap.isNull():
            return
        bounds = self.rect().adjusted(8, 6, -8, -10)
        size = self.pixmap.size().scaled(bounds.size(), Qt.KeepAspectRatio)
        pixel_ratio = self.devicePixelRatioF()
        scaled = self.pixmap.scaled(size * pixel_ratio, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        scaled.setDevicePixelRatio(pixel_ratio)
        painter = QPainter(self)
        painter.drawPixmap(bounds.center().x() - size.width() // 2, bounds.center().y() - size.height() // 2, scaled)

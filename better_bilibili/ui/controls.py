from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QSizePolicy, QSpinBox, QToolButton

from .sidebar import icon


class Stepper(QSpinBox):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.setButtonSymbols(QSpinBox.NoButtons)
        self.buttons = []
        for title, action, path in [
            ("减少", self.stepDown, "M5 12H19"),
            ("增加", self.stepUp, "M5 12H19M12 5V19"),
        ]:
            button = QToolButton(self)
            button.setAccessibleName(title)
            button.setToolTip(title)
            button.setIcon(icon(path, "#515360"))
            button.setIconSize(QSize(19, 19))
            button.setFixedSize(28, 28)
            button.setCursor(Qt.PointingHandCursor)
            button.setFocusPolicy(Qt.NoFocus)
            button.setAutoRepeat(True)
            button.clicked.connect(action)
            self.buttons.append(button)
        self.valueChanged.connect(self.sync)
        self.sync()

    def sync(self):
        self.buttons[0].setEnabled(self.value() > self.minimum())
        self.buttons[1].setEnabled(self.value() < self.maximum())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for i, button in enumerate(self.buttons):
            button.move(self.width() - 62 + i * 29, (self.height() - 28) // 2)
            button.raise_()


class Switch(QCheckBox):
    def __init__(self, title):
        super().__init__(title)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(34)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 60, 34)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor("#26262B"))
        p.drawText(self.rect(), Qt.AlignLeft | Qt.AlignVCenter, self.text())
        x = self.width() - 46
        on = self.isChecked()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FF2C55" if on else "#E0E1E5"))
        p.drawRoundedRect(QRectF(x, 5, 44, 24), 12, 12)
        p.setBrush(QColor("#15151D" if on else "#787981"))
        p.drawEllipse(QRectF(x + (23 if on else 3), 8, 18, 18))
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#FF9BAF"), 1))
            p.drawRoundedRect(QRectF(x - 1, 3, 46, 28), 14, 14)
        p.end()

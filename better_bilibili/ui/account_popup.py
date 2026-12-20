from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .sidebar import icon

GEAR = "M10 2H14L15 5L18 6L21 6L23 10L20 12L21 15L22 17L19 20L16 19L14 22H10L8 19L5 20L2 17L4 14V10L1 9L3 5L7 6L9 5ZM16 12A4 4 0 1 1 8 12A4 4 0 1 1 16 12"
USER_X = "M13 7A4 4 0 1 1 5 7A4 4 0 1 1 13 7M2 21V19Q2 15 7 15H11Q16 15 16 20V21M17 6L23 12M23 6L17 12"


class AccountPopup(QWidget):
    settingsRequested = Signal()
    logoutRequested = Signal()

    def __init__(self, parent):
        super().__init__(
            parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setObjectName("accountPopup")
        self.setFixedWidth(242)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        card = QFrame(objectName="accountCard")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(31)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(24, 32, 52, 45))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)
        box = QVBoxLayout(card)
        box.setContentsMargins(10, 12, 10, 10)
        box.setSpacing(4)
        head = QHBoxLayout()
        head.setContentsMargins(8, 4, 8, 10)
        head.setSpacing(12)
        self.badge = QLabel(objectName="initial")
        self.badge.setFixedSize(40, 40)
        self.badge.setAlignment(Qt.AlignCenter)
        self.name = QLabel(objectName="username")
        for label in (self.name, self.badge):
            label.setTextFormat(Qt.PlainText)
        head.addWidget(self.badge)
        text = QVBoxLayout()
        text.setSpacing(3)
        text.addWidget(self.name)
        text.addWidget(QLabel("• 已登录", objectName="online"))
        head.addLayout(text, 1)
        box.addLayout(head)
        line = QFrame(objectName="divider")
        line.setFixedHeight(1)
        box.addWidget(line)
        box.addSpacing(2)
        for title, svg, color, signal in [
            ("账号与设置", GEAR, "#374151", self.settingsRequested),
            ("退出当前账号", USER_X, "#EF334E", self.logoutRequested),
        ]:
            action = QPushButton("  " + title)
            action.setIcon(icon(svg, color))
            action.setIconSize(QSize(19, 19))
            action.setCursor(Qt.PointingHandCursor)
            action.setFixedHeight(37)
            action.setObjectName("logout" if svg == USER_X else "preferences")
            action.clicked.connect(lambda _, s=signal: self.choose(s))
            box.addWidget(action)

    def choose(self, signal):
        self.hide()
        signal.emit()

    def open_above(self, anchor, name):
        self.name.setText(self.name.fontMetrics().elidedText(name, Qt.ElideRight, 143))
        self.name.setToolTip(name)
        self.badge.setText(name[0].upper())
        self.setAccessibleName(f"{name} · 已登录")
        self.adjustSize()
        pos = anchor.mapToGlobal(QPoint(-12, 7 - self.height()))
        screen = anchor.screen().availableGeometry()
        self.move(
            max(screen.left(), min(pos.x(), screen.right() - self.width())),
            max(screen.top(), pos.y()),
        )
        self.show()
        self.setFocus()

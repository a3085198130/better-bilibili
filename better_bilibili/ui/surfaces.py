from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsDropShadowEffect


def shadow(widget, blur=28, alpha=20):
    effect = QGraphicsDropShadowEffect(widget)
    effect.setColor(QColor(32, 30, 52, alpha))
    effect.setBlurRadius(blur)
    effect.setOffset(0, 6)
    widget.setGraphicsEffect(effect)
    return effect

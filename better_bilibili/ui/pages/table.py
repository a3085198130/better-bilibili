from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

STATES = {
    "waiting": "等待中",
    "downloading": "下载中",
    "completed": "已完成",
    "failed": "失败",
    "paused": "已暂停",
    "cancelled": "已取消",
}


def quality_box(default):
    box = QComboBox()
    box.addItems(["4K", "1080p", "720p", "仅音频"])
    box.setCurrentText(default)
    return box


class Table(QTableWidget):
    def __init__(self, columns, height=64):
        super().__init__(0, len(columns))
        self.setHorizontalHeaderLabels(list(columns))
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(height)
        self.setShowGrid(False)
        self.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.setHorizontalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
        self.horizontalHeader().setMinimumSectionSize(36)
        for col, width in enumerate(columns.values()):
            if width:
                self.setColumnWidth(col, width)
            else:
                self.flex = col
                self.setColumnWidth(col, 160)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_columns()

    def fit_columns(self):
        if hasattr(self, "flex"):
            fixed = sum(
                self.columnWidth(i) for i in range(self.columnCount()) if i != self.flex
            )
            self.setColumnWidth(
                self.flex,
                max(
                    94 if self.columnCount() == 9 else 160,
                    self.viewport().width() - fixed,
                ),
            )

    def cell(self, row, col, value):
        item = QTableWidgetItem(str(value))
        item.setToolTip(str(value))
        self.setItem(row, col, item)
        return item

    def actions(self, row, col, buttons):
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(2, 0, 6, 0)
        layout.setSpacing(4)
        for text, callback in buttons:
            button = QPushButton(text, objectName="action")
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _, fn=callback: fn())
            layout.addWidget(button)
        self.setCellWidget(row, col, widget)

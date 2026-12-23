from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..player import show_player
from .common import Empty


class Notifications(QWidget):
    def __init__(self, monitor, open_space):
        super().__init__()
        self.monitor = monitor
        self.open_space = open_space
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        bar.addStretch()
        for title, callback in [("全部标为已读", self.read), ("清空通知", self.clear)]:
            button = QPushButton(title)
            button.clicked.connect(callback)
            bar.addWidget(button)
        self.list = QListWidget()
        self.list.setStyleSheet(
            "QListWidget{background:white;border:1px solid #E9EBEF;border-radius:16px;padding:10px} QListWidget::item{padding:16px;border-bottom:1px solid #F1F2F5} QListWidget::item:selected{background:#FFF0F3;color:#FF2C55}"
        )
        self.list.itemClicked.connect(self.open_item)
        layout.addWidget(self.list, 1)
        self.empty = Empty("暂无通知，监控提醒和下载结果会显示在这里")
        layout.addWidget(self.empty, 1)
        monitor.notification.connect(self.refresh)
        monitor.downloads.changed.connect(self.refresh)
        self.refresh()

    def read(self):
        self.modify("UPDATE Notification SET is_read=1 WHERE is_read=0")

    def clear(self):
        if (
            QMessageBox.question(self, "清空通知", "确定删除所有通知记录？")
            == QMessageBox.Yes
        ):
            self.modify("DELETE FROM Notification")

    def modify(self, sql, args=()):
        with self.monitor.db as db:
            db.execute(sql, args)
        self.refresh()
        self.monitor.changed.emit()

    def open_item(self, item):
        key, uid, path = item.data(Qt.UserRole)
        self.modify("UPDATE Notification SET is_read=1 WHERE id=?", (key,))
        if path:
            if Path(path).is_file():
                show_player(self.window(), Path(path).name, path=path)
            else:
                QMessageBox.warning(self, "打开失败", "无法打开本地视频")
        elif uid:
            self.open_space(uid)

    def refresh(self):
        self.list.clear()
        for key, message, created, seen, uid, path in self.monitor.db.execute(
            "SELECT id,message,created,is_read,uid,path FROM Notification ORDER BY id DESC"
        ):
            stamp = datetime.fromtimestamp(created).strftime("%Y-%m-%d %H:%M")
            self.list.addItem(("" if seen else "●  ") + stamp + "    " + message)
            item = self.list.item(self.list.count() - 1)
            item.setData(Qt.UserRole, (key, uid, path))
            item.setToolTip(path or ("进入用户主页" if uid else "标为已读"))
        self.empty.setVisible(not self.list.count())
        self.list.setVisible(bool(self.list.count()))

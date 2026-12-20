from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QCursor, QDesktopServices
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .sidebar import LOGO, icon

PROJECT = "https://gitlab.com/a3085198130/better-bilibili"


class Tray(QSystemTrayIcon):
    def __init__(self, window, monitor):
        super().__init__(icon(LOGO), window)
        self.window = window
        self.monitor = monitor
        self.setToolTip("Better-Bilibili")
        self.menu = QMenu(window)
        self.menu.setAttribute(Qt.WA_TranslucentBackground)
        self.menu.setStyleSheet("""
            QMenu {
                background: white; border: 1px solid #EDEDF0;
                border-radius: 10px; padding: 8px 0; min-width: 116px;
            }
            QMenu::item {
                padding: 5px 24px; font-size: 13px; color: #202126;
                background: transparent; border: none;
            }
            QMenu::item:selected, QMenu::item:pressed {
                background: #E9E9EC; color: #202126;
            }
        """)
        self.menu.addAction("显示主窗口", self.restore)
        self.menu.addAction("设置", self.settings)
        self.toggle = self.menu.addAction(
            "暂停监控", lambda: monitor.set_paused(not monitor.paused)
        )
        self.menu.addAction(
            "意见反馈",
            lambda: QDesktopServices.openUrl(QUrl(PROJECT + "/-/issues/new")),
        )
        self.menu.addAction("官网", lambda: QDesktopServices.openUrl(QUrl(PROJECT)))
        self.menu.addAction("退出应用", window.exit_app)
        self.activated.connect(self.activate)
        self.messageClicked.connect(self.open_notifications)
        monitor.changed.connect(self.refresh)
        monitor.notification.connect(self.notify)
        self.refresh()
        if self.isSystemTrayAvailable():
            self.show()

    def refresh(self):
        self.toggle.setText("恢复监控" if self.monitor.paused else "暂停监控")

    def notify(self, text):
        if self.isVisible() and self.supportsMessages():
            self.showMessage(
                "Better-Bilibili · 投稿更新", text, QSystemTrayIcon.Information, 6000
            )

    def activate(self, reason):
        if reason == QSystemTrayIcon.Context:
            self.menu.popup(QCursor.pos())
        elif reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.restore()

    def settings(self):
        self.restore()
        self.window.navigate(11)

    def restore(self):
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    def open_notifications(self):
        self.restore()
        self.window.navigate(8)

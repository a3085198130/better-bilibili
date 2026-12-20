from datetime import datetime
from logging import INFO, Formatter, getLogger
from logging.handlers import QueueHandler, QueueListener, TimedRotatingFileHandler
from queue import SimpleQueue

from PySide6.QtCore import QEvent, QSize, Qt, QUrl, Slot
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from .pages.table import STATES
from .sidebar import icon

FOLDER = "M2 6Q2 4 4 4H9L12 7H20Q22 7 22 9V18Q22 20 20 20H4Q2 20 2 18ZM2 10H22"
ARROW = "M6 15L12 9L18 15"


class FloatingBar(QFrame):
    def __init__(self, window):
        super().__init__(window.centralWidget())
        self.window_ref = window
        folder = window.cfg.root / "logs"
        folder.mkdir(exist_ok=True)
        queue = SimpleQueue()
        self.logger = getLogger(f"better_bilibili.activity.{id(self)}")
        self.logger.propagate = False
        self.logger.setLevel(INFO)
        self.handler = QueueHandler(queue)
        self.logger.addHandler(self.handler)
        self.output = TimedRotatingFileHandler(
            folder / "app.log",
            when="midnight",
            backupCount=14,
            encoding="utf8",
            delay=True,
        )
        self.output.setFormatter(Formatter("%(asctime)s %(message)s"))
        self.listener = QueueListener(queue, self.output)
        self.listener.start()
        self.setObjectName("floatingBar")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setColor(QColor(28, 37, 58, 38))
        shadow.setOffset(0, 4)
        shadow.setBlurRadius(22)
        self.setGraphicsEffect(shadow)
        row = QHBoxLayout(self)
        row.setContentsMargins(5, 5, 5, 5)
        row.setSpacing(2)
        self.progress = QPushButton("进度")
        self.progress.setObjectName("progressLink")
        self.progress.clicked.connect(lambda: window.navigate(5))
        self.count = QLabel(objectName="activeCount")
        self.count.setAlignment(Qt.AlignCenter)
        self.count.setFixedSize(19, 19)
        self.count.installEventFilter(self)
        self.count.setCursor(Qt.PointingHandCursor)
        self.logs = QPushButton("日志")
        self.folder = QPushButton()
        self.folder.setIcon(icon(FOLDER, "#566074"))
        self.folder.setToolTip("打开下载目录")
        self.folder.clicked.connect(self.open_folder)
        self.arrow = QPushButton()
        self.arrow.clicked.connect(lambda: self.collapse(not self.small))
        for w in (self.progress, self.count, self.logs, self.folder, self.arrow):
            row.addWidget(w)
            if isinstance(w, QPushButton):
                w.setFixedSize(48 if w.text() else 34, 34)
                w.setIconSize(QSize(18, 18))
                w.setCursor(Qt.PointingHandCursor)
        self.dialog = QDialog(window)
        self.dialog.setWindowTitle("工作台日志 · 本次运行")
        self.dialog.resize(630, 390)
        self.text = QPlainTextEdit(readOnly=True)
        self.text.setMaximumBlockCount(1000)
        QVBoxLayout(self.dialog).addWidget(self.text)
        self.logs.clicked.connect(self.show_logs)
        self.previous = None
        self.last_status = ""
        self.collapse(False)
        self.parentWidget().installEventFilter(self)
        self.write("工作台启动")
        window.monitor.notification.connect(self.write)
        window.monitor.checked.connect(self.write)
        window.manager.changed.connect(self.log_tasks)
        self.log_tasks()
        self.raise_()

    def show_logs(self):
        self.dialog.showNormal()
        self.dialog.raise_()
        self.dialog.activateWindow()

    def open_folder(self):
        if not QDesktopServices.openUrl(
            QUrl.fromLocalFile(self.window_ref.cfg.data["download_dir"])
        ):
            QMessageBox.warning(self, "打开失败", "请在设置中检查下载目录")

    def collapse(self, small):
        self.small = small
        for widget in (self.progress, self.logs, self.folder):
            widget.setVisible(not small)
        self.arrow.setToolTip("展开工具栏" if small else "折叠工具栏")
        self.arrow.setIcon(icon("M6 9L12 15L18 9" if small else ARROW, "#606879"))
        self.update_count()

    def update_count(self):
        n = len(self.window_ref.manager.active)
        self.count.setText(str(n))
        self.count.setVisible(not self.small and n > 0)
        self.setFixedSize(44 if self.small else 204 if n else 184, 44)
        self.place()

    def place(self):
        parent = self.parentWidget()
        self.move(
            parent.width() - self.width() - 20, parent.height() - self.height() - 14
        )

    def eventFilter(self, obj, event):
        if obj is self.count and event.type() == QEvent.MouseButtonRelease:
            self.progress.click()
            return True
        if event.type() == QEvent.Resize:
            self.place()
        return super().eventFilter(obj, event)

    @Slot(str)
    def write(self, message):
        self.logger.info("%s", message)
        self.text.appendPlainText(datetime.now().strftime("%H:%M:%S") + "   " + message)

    def shutdown(self):
        if self.listener:
            self.logger.removeHandler(self.handler)
            self.listener.stop()
            self.listener = None
            self.output.close()

    def sync(self, status):
        self.update_count()
        if status != self.last_status:
            self.write(status)
            self.last_status = status

    def log_tasks(self):
        tasks = {
            k: (title, state, error)
            for k, title, state, error in self.window_ref.db.execute(
                "SELECT d.id,v.title,d.status,d.error FROM DownloadTask d LEFT JOIN Video v USING(bvid)"
            )
        }
        if self.previous is not None:
            for key, (title, state, error) in tasks.items():
                if self.previous.get(key) != (title, state, error):
                    self.write(
                        f"#{key}  {STATES.get(state, state)} · {title or '视频'}"
                        + (f" · {error}" if error else "")
                    )
            for key in self.previous.keys() - tasks.keys():
                self.write(f"#{key}  已删除记录")
        self.previous = tasks

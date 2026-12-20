from PySide6.QtCore import Qt, QTimer, Signal, Slot
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.auth_service import Challenge, Login
from ..core.personal import save_cookie
from ..workers.base import Worker


class LoginDialog(QDialog):
    loggedIn = Signal(object)

    def __init__(self, parent, service, pool):
        super().__init__(parent)
        self.setWindowTitle("登录 B 站 · Better-Bilibili")
        self.setWindowModality(Qt.WindowModal)
        self.setFixedSize(430, 500)
        self.service = service
        self.pool = pool
        self.pending = None
        self.key = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(2000)
        self.timer.timeout.connect(self.poll)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)
        layout.addWidget(QLabel("登录 B 站", objectName="title"))
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        scan = QWidget()
        layout1 = QVBoxLayout(scan)
        self.image = QLabel()
        self.image.setAlignment(Qt.AlignCenter)
        layout1.addWidget(self.image, 1)
        self.refresh = QPushButton("刷新二维码")
        self.refresh.clicked.connect(self.generate)
        layout1.addWidget(self.refresh)
        self.tabs.addTab(scan, "扫码登录")
        manual = QWidget()
        layout2 = QVBoxLayout(manual)
        layout2.addWidget(
            QLabel("仅粘贴本人账号的凭据，验证后保存至系统凭据库。", objectName="muted")
        )
        self.input = QPlainTextEdit()
        self.input.setPlaceholderText("粘贴 SESSDATA 值或完整 Cookie")
        self.input.setUndoRedoEnabled(False)
        layout2.addWidget(self.input)
        self.submit = QPushButton("验证并登录", objectName="primary")
        self.submit.clicked.connect(self.verify)
        layout2.addWidget(self.submit)
        self.tabs.addTab(manual, "Cookie 登录")
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(40)
        layout.addWidget(self.status)
        self.tabs.currentChanged.connect(self.switch)

    def begin(self, text=""):
        self.tabs.blockSignals(True)
        self.tabs.setCurrentIndex(int(bool(text)))
        self.tabs.blockSignals(False)
        self.input.setPlainText(text)
        self.open()
        self.switch(self.tabs.currentIndex())
        if text:
            self.verify()

    def cancel(self):
        self.timer.stop()
        self.pending = None
        self.key = None
        self.image.clear()

    def done(self, result):
        self.cancel()
        self.input.clear()
        super().done(result)

    def switch(self, index):
        self.cancel()
        if index == 0:
            self.generate()
        else:
            self.submit.setEnabled(True)
            self.status.setText("请勿向他人分享 Cookie")
            self.input.setFocus()

    def start(self, fn, *args):
        job = Worker(fn, *args)
        self.pending = job.result
        job.result.done.connect(self.receive)
        job.result.failed.connect(self.failure)
        self.pool.start(job)

    def generate(self):
        self.cancel()
        self.refresh.setEnabled(False)
        self.status.setText("正在申请二维码…")
        self.start(self.service.generate)

    def poll(self):
        if self.key and self.pending is None:
            self.start(self.service.poll, self.key)

    def verify(self):
        self.submit.setEnabled(False)
        self.status.setText("正在验证账号…")
        self.start(self.service.verify, self.input.toPlainText())

    @Slot(str)
    def failure(self, message):
        if self.pending is None or self.sender() is not self.pending:
            return
        self.pending = None
        self.refresh.setEnabled(True)
        self.submit.setEnabled(True)
        self.status.setText(message[:100])

    @Slot(object)
    def receive(self, result):
        if self.pending is None or self.sender() is not self.pending:
            return
        self.pending = None
        self.refresh.setEnabled(True)
        if isinstance(result, Login):
            try:
                save_cookie(result.cookie)
            except ValueError as exc:
                self.submit.setEnabled(True)
                self.status.setText(str(exc))
                return
            self.loggedIn.emit(result.account)
            self.accept()
            return
        if isinstance(result, Challenge):
            self.key = result.key
            matrix = result.matrix
            step = max(1, 244 // len(matrix))
            image = QPixmap(len(matrix) * step, len(matrix) * step)
            image.fill(Qt.white)
            painter = QPainter(image)
            for y, line in enumerate(matrix):
                for x, black in enumerate(line):
                    if black:
                        painter.fillRect(x * step, y * step, step, step, Qt.black)
            painter.end()
            self.image.setPixmap(image)
        elif result == 86038:
            self.cancel()
            self.status.setText("二维码已过期，请点击刷新")
            return
        self.status.setText(
            "已扫码，请在手机上确认登录"
            if result == 86090
            else "请使用哔哩哔哩客户端扫码"
        )
        self.timer.start()

import httpx
from PySide6.QtCore import QObject, Qt, Signal, Slot
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout

from ...core.bilibili_api import image_bytes
from ...core.user_space import explain
from ...workers.base import Worker


class Empty(QFrame):
    def __init__(self, message, action=None, callback=None):
        super().__init__(objectName="card")
        box = QVBoxLayout(self)
        box.setAlignment(Qt.AlignCenter)
        box.setSpacing(18)
        self.label = QLabel(
            message, objectName="panelHeading", alignment=Qt.AlignCenter
        )
        self.label.setTextFormat(Qt.PlainText)
        self.label.setWordWrap(True)
        box.addWidget(self.label)
        if action:
            self.button = QPushButton(action, objectName="primary")
            self.button.clicked.connect(callback)
            box.addWidget(self.button, 0, Qt.AlignCenter)


class Request(QObject):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, owner, pool, done, failed):
        super().__init__(owner)
        self.pool = pool
        self.pending = None
        self.done.connect(done)
        self.failed.connect(failed)

    def start(self, fn, *args):
        worker = Worker(fn, *args)
        self.pending = worker.result
        self.pending.done.connect(self.success)
        self.pending.failed.connect(self.error)
        self.pool.start(worker)

    @Slot(object)
    def success(self, value):
        if self.pending is not None and self.sender() is self.pending:
            self.pending = None
            self.done.emit(value)

    @Slot(str)
    def error(self, message):
        if self.pending is not None and self.sender() is self.pending:
            self.pending = None
            self.failed.emit(explain(message))


class Covers(QObject):
    ready = Signal(str, QPixmap)

    def __init__(self, owner, pool):
        super().__init__(owner)
        self.pool = pool
        self.cache = {}
        self.busy = set()

    def get(self, url):
        if not url or url in self.busy:
            return
        if url in self.cache:
            self.ready.emit(url, self.cache[url])
            return
        self.busy.add(url)
        worker = Worker(fetch_image, url)
        worker.result.done.connect(self.paint)
        self.pool.start(worker)

    @Slot(object)
    def paint(self, result):
        url, raw = result
        self.busy.discard(url)
        pix = QPixmap()
        if pix.loadFromData(raw):
            if len(self.cache) >= 160:
                self.cache.pop(next(iter(self.cache)))
            self.cache[url] = pix
            self.ready.emit(url, pix)


def fetch_image(url):
    try:
        return url, image_bytes(url)
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):
        return url, b""

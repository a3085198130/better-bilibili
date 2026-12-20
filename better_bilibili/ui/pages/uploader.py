from datetime import datetime
from threading import Event

from PySide6.QtCore import QSize, Qt, QThreadPool, QTimer, Signal, Slot
from PySide6.QtGui import QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...core.bilibili_api import image_bytes
from ...core.personal import library
from ...workers.base import Worker
from ...workers.parse_worker import ParseWorker
from ..surfaces import shadow
from .common import Empty
from .table import STATES, Table, quality_box


def duration(value):
    if isinstance(value, str):
        return value
    if not value:
        return "—"
    minutes, seconds = divmod(value, 60)
    return f"{minutes}:{seconds:02}"


class Uploader(QWidget):
    authenticated = Signal(str)
    expired = Signal()

    def __init__(self, manager, kind=None):
        super().__init__()
        self.manager = manager
        self.kind = kind
        self.cancel = Event()
        self.pending = None
        self.selected = set()
        self.videos = {}
        self.items = {}
        self.parsers = set()
        self.uid = None
        self.images = QThreadPool(self)
        self.images.setMaxThreadCount(5)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.input = QLineEdit(placeholderText="BV / AV、视频链接、UID 或空间链接")
        self.order = QComboBox()
        self.order.addItems(["最新发布", "最多播放"])
        self.folders = QComboBox()
        self.folders.setMinimumContentsLength(10)
        self.folders.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon
        )
        self.folders.activated.connect(self.start)
        self.search = QPushButton("刷新列表" if kind else "解析")
        self.download = QPushButton("下载选中", objectName="primary")
        self.quality = quality_box(manager.cfg.data["default_quality"])
        for w in (
            self.input,
            self.order,
            self.folders,
            self.search,
            self.quality,
            self.download,
        ):
            row.addWidget(w)
        self.input.setVisible(not kind)
        self.order.setVisible(not kind)
        self.folders.setVisible(kind == "favorites")
        self.search.clicked.connect(self.start)
        self.input.returnPressed.connect(self.start)
        self.card = QFrame(objectName="card")
        shadow(self.card)
        profile = QHBoxLayout(self.card)
        profile.setContentsMargins(18, 12, 18, 12)
        self.avatar = QLabel()
        self.bio = QLabel(objectName="sectionTitle")
        self.avatar.setFixedSize(74, 74)
        self.avatar.setAlignment(Qt.AlignCenter)
        self.avatar.setStyleSheet(
            "background:#FFF0F3;border-radius:37px;color:#FF2C55;font-size:24px"
        )
        self.metrics = QLabel(objectName="panelHeading")
        self.watch = QPushButton("添加监控", objectName="action")
        self.profile = profile
        self.toolbar_layout = row
        self.watch.setVisible(not kind)
        self.bio.setTextFormat(Qt.PlainText)
        profile.addWidget(self.avatar)
        profile.addWidget(self.bio)
        profile.addWidget(self.watch)
        profile.addStretch()
        profile.addWidget(self.metrics)
        layout.addWidget(self.card)
        self.card.hide()
        self.message = QLabel(
            "点击刷新列表，使用设置中保存的 Cookie 读取账号内容。"
            if kind
            else "粘贴 BV / AV 号、视频链接或 UP 主空间链接。"
        )
        self.message.setTextFormat(Qt.PlainText)
        self.message.setWordWrap(True)
        toolbar = QHBoxLayout()
        toolbar.addWidget(self.message, 1)
        self.reload = QPushButton("重新加载")
        self.reload.clicked.connect(self.start)
        self.reload.hide()
        toolbar.addWidget(self.reload)
        self.actions = toolbar
        layout.addLayout(toolbar)
        self.grid = Table(
            {
                "选择": 48,
                "封面": 106,
                "标题": 0,
                "BV 号": 134,
                "时长": 68,
                "发布时间": 108,
                "状态": 78,
            },
            76,
        )
        self.grid.setIconSize(QSize(92, 54))
        self.grid.itemChanged.connect(self.change)
        layout.addWidget(self.grid, 1)
        if kind:
            self.empty = Empty("暂无视频")
            layout.addWidget(self.empty, 1)
            self.grid.hide()
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.prev = QPushButton("上一页")
        self.next = QPushButton("下一页")
        self.count = QLabel()
        self.number = QLabel()
        self.all = QPushButton("全选本页")
        self.clear_selection = clear = QPushButton("清空选择")
        for w in (self.all, clear, self.count, self.prev, self.number, self.next):
            bar.addWidget(w)
        self.prev.clicked.connect(
            lambda: self.load(str(self.uid), self.page - 1, self.sort)
        )
        self.next.clicked.connect(
            lambda: self.load(str(self.uid), self.page + 1, self.sort)
        )
        self.all.clicked.connect(lambda: self.select(True))
        clear.clicked.connect(lambda: self.select(False))
        self.page = self.pages = 0
        self.busy(False)
        self.update_count()
        manager.changed.connect(self.statuses)

    def reset_account(self):
        self.cancel.set()
        self.cancel = Event()
        self.pending = None
        self.images.clear()
        self.items = {}
        self.videos.clear()
        self.selected.clear()
        self.uid = None
        self.grid.setRowCount(0)
        self.card.hide()
        self.folders.clear()
        self.page = self.pages = 0
        self.number.clear()
        self.busy(False)
        self.update_count()
        self.grid.hide()
        self.empty.show()
        self.message.setText("账号凭据已更新，请刷新列表。")

    @Slot(object)
    def library_done(self, result):
        if self.sender() is self.pending and self.pending is not None:
            self.pending = None
            self.authenticated.emit(result[3]["name"])
            self.render(result)

    @Slot(str)
    def library_error(self, message):
        if self.sender() is self.pending and self.pending is not None:
            self.pending = None
            if "-101" in message or "已失效" in message:
                self.expired.emit()
            self.error(message)

    def start(self):
        self.load(
            self.input.text(),
            1,
            self.folders.currentData()
            if self.kind
            else ["pubdate", "click"][self.order.currentIndex()],
        )

    def busy(self, on):
        for w in (self.input, self.search, self.order, self.folders):
            w.setEnabled(not on)
        self.reload.setEnabled(not on)
        self.prev.setEnabled(not on and self.page > 1)
        self.next.setEnabled(not on and self.page < self.pages)

    def load(self, value, page, order):
        self.busy(True)
        self.message.setText("正在读取视频…")
        if self.kind:
            self.empty.label.setText("正在加载…")
            job = Worker(library, self.kind, page, order, self.cancel)
            self.pending = job.result
            job.result.done.connect(self.library_done)
            job.result.failed.connect(self.library_error)
            self.images.start(job)
            return
        worker = ParseWorker(value, page, order, self)
        self.parsers.add(worker)
        worker.parsed.connect(self.render)
        worker.failed.connect(self.error)
        worker.finished.connect(self.release)
        worker.start()

    @Slot()
    def release(self):
        worker = self.sender()
        self.parsers.discard(worker)
        worker.deleteLater()

    @Slot(str)
    def error(self, msg):
        self.message.setText("读取失败，请稍后重试。 " + msg[:150])
        if self.kind:
            self.empty.label.setText("无法读取列表，请重试")
            self.folders.setCurrentIndex(
                self.folders.findData(getattr(self, "sort", None))
            )
        self.busy(False)

    @Slot(object)
    def render(self, result):
        uid, self.page, self.sort, profile, videos, total = result
        if self.uid != uid:
            self.selected.clear()
            self.videos.clear()
        self.uid = uid
        self.creator = profile
        self.videos.update((v["bvid"], v) for v in videos)
        size = 20 if self.kind else 30
        self.pages = (total + size - 1) // size
        if self.kind:
            self.folders.clear()
            for key, title in profile["folders"]:
                self.folders.addItem(title, key)
            self.folders.setCurrentIndex(self.folders.findData(self.sort))
            self.bio.setText(f"{profile['name']}    UID {uid[0]}")
        title = {"likes": "最近点赞", "favorites": "收藏夹"}.get(self.kind, "公开投稿")
        self.message.setText(
            f"{title}   ·   共 {total} 条    本页 {len(videos)} 个可显示视频"
        )
        self.card.show()
        self.reload.setVisible(not self.kind)
        self.images.clear()
        self.avatar.setText(profile["name"][:1])
        self.grid.clearContents()
        self.grid.setRowCount(len(videos))
        if self.kind:
            self.empty.label.setText("暂无视频")
            self.empty.setVisible(not videos)
            self.grid.setVisible(bool(videos))
        self.items = {}
        if profile.get("face"):
            self.picture("", profile["face"])
        self.grid.blockSignals(True)
        for row, v in enumerate(videos):
            key = v["bvid"]
            check = self.grid.cell(row, 0, "")
            check.setData(Qt.UserRole, key)
            check.setCheckState(Qt.Checked if key in self.selected else Qt.Unchecked)
            self.items[key] = self.grid.cell(row, 1, "")
            if v.get("pic"):
                self.picture(key, v["pic"])
            author = v.get("creator", {}).get("name", "")
            self.grid.cell(row, 2, v["title"] + ("\n" + author if author else ""))
            self.grid.cell(row, 3, key)
            self.grid.cell(row, 4, duration(v.get("duration")))
            self.grid.cell(
                row,
                5,
                datetime.fromtimestamp(v["created"]).strftime("%Y-%m-%d\n%H:%M")
                if v.get("created")
                else "—",
            )
            self.grid.cell(row, 6, "—")
        self.grid.blockSignals(False)
        self.statuses()
        self.number.setText(f"{self.page} / {max(1, self.pages)}")
        self.update_count()
        self.busy(False)
        QTimer.singleShot(0, self.grid.scrollToTop)

    def statuses(self):
        if not self.items:
            return
        placeholders = ",".join("?" for _ in self.items)
        states = dict(
            self.manager.db.execute(
                f"SELECT bvid,status FROM DownloadTask WHERE bvid IN ({placeholders}) ORDER BY id",
                tuple(self.items),
            )
        )
        for key, item in self.items.items():
            self.grid.item(item.row(), 6).setText(STATES.get(states.get(key), "未下载"))

    def picture(self, key, url):
        items = self.items
        job = Worker(lambda: (items, key, image_bytes(url)))
        job.result.done.connect(self.paint_image)
        self.images.start(job)

    @Slot(object)
    def paint_image(self, data):
        items, key, content = data
        pix = QPixmap()
        if items is not self.items or not pix.loadFromData(content):
            return
        if key:
            self.items[key].setIcon(QIcon(pix))
        else:
            image = QPixmap(72, 72)
            image.fill(Qt.transparent)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.Antialiasing)
            clip = QPainterPath()
            clip.addEllipse(0, 0, 72, 72)
            painter.setClipPath(clip)
            painter.drawPixmap(
                0,
                0,
                pix.scaled(
                    72, 72, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
                ),
            )
            painter.end()
            self.avatar.setPixmap(image)

    def change(self, item):
        if item.column() != 0:
            return
        key = item.data(Qt.UserRole)
        if item.checkState() == Qt.Checked:
            self.selected.add(key)
        else:
            self.selected.discard(key)
        self.update_count()

    def select(self, on):
        if not on:
            self.selected.clear()
        for i in range(self.grid.rowCount()):
            self.grid.item(i, 0).setCheckState(Qt.Checked if on else Qt.Unchecked)
        self.update_count()

    def update_count(self):
        self.download.setEnabled(bool(self.selected))
        self.count.setText(f"已选 {len(self.selected)} 个")

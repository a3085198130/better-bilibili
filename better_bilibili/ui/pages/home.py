"""Search and popular video feeds."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...core import discovery
from .common import Covers, Empty, Request
from .table import quality_box
from .uploader import duration


class AuthorCard(QFrame):
    def __init__(self, uid, open_space):
        super().__init__(objectName="card")
        self.uid = uid
        self.open_space = open_space
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.open_space(self.uid)
        else:
            super().mouseReleaseEvent(event)


class Feed(QWidget):
    kind = None
    creator = None

    def __init__(self, window, popular=False):
        super().__init__()
        self.host = window
        self.popular = popular
        self.request = Request(self, window.network, self.render, self.error)
        self.covers = Covers(self, window.pictures)
        self.covers.ready.connect(self.paint_cover)
        self.targets = {}
        self.videos = {}
        self.selected = set()
        self.checks = []
        self.page = 1
        self.more = False
        self.criteria = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.query = QLineEdit(placeholderText="输入视频关键词或 UP 主昵称")
        self.types = QComboBox()
        self.types.addItems(["视频", "UP主"])
        self.go = QPushButton("刷新热门" if popular else "搜索", objectName="primary")
        self.go.clicked.connect(self.start)
        self.query.returnPressed.connect(self.start)
        self.types.activated.connect(self.start)
        if popular:
            row.addWidget(QLabel("B 站热门", objectName="panelHeading"), 1)
        else:
            row.addWidget(self.query, 1)
            row.addWidget(self.types)
        row.addWidget(self.go)
        self.quality = quality_box(window.cfg.data["default_quality"])
        self.batch = QPushButton("下载选中", objectName="primary")
        self.batch.clicked.connect(lambda: window.enqueue(self))
        self.all = QCheckBox("全选本页")
        self.all.clicked.connect(self.select)
        for widget in (self.all, self.quality, self.batch):
            row.addWidget(widget)
        self.empty = Empty("输入关键词，搜索视频或 UP 主")
        layout.addWidget(self.empty, 1)
        self.scroll = QScrollArea(widgetResizable=True)
        layout.addWidget(self.scroll, 1)
        self.scroll.hide()
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.info = QLabel(objectName="muted")
        bar.addWidget(self.info, 1)
        self.prev = QPushButton("上一页")
        self.next = QPushButton("下一页")
        self.prev.clicked.connect(lambda: self.load(self.page - 1))
        self.next.clicked.connect(lambda: self.load(self.page + 1))
        for button in (self.prev, self.next):
            bar.addWidget(button)
        self.sync()

    def start(self):
        word = self.query.text().strip()
        mode = (
            "popular"
            if self.popular
            else ("video", "bili_user")[self.types.currentIndex()]
        )
        if not self.popular and not word:
            self.query.setFocus()
            return
        if mode == "bili_user" and word.isdecimal():
            self.host.open_space(word)
            return
        self.criteria = (mode, word)
        self.load(1)

    def load(self, page):
        self.page = page
        self.more = False
        self.selected.clear()
        self.checks.clear()
        self.targets.clear()
        self.authors = []
        self.videos.clear()
        self.scroll.hide()
        self.empty.show()
        self.empty.label.setText("正在加载…")
        self.request.start(discovery.browse, *self.criteria, page)
        self.sync()

    def error(self, message):
        self.empty.label.setText("加载失败，请重试\n" + message)
        self.sync()

    def render(self, result):
        items, self.more = result
        users = self.criteria[0] == "bili_user"
        self.authors = items if users else []
        body = QWidget()
        grid = QGridLayout(body)
        grid.setSpacing(14)
        grid.setAlignment(Qt.AlignTop)
        cols = max(2, self.width() // 290)
        for col in range(cols):
            grid.setColumnStretch(col, 1)
        for n, item in enumerate(items):
            card = (
                AuthorCard(item["mid"], self.host.open_space)
                if users
                else QFrame(objectName="card")
            )
            card.setMinimumWidth(200)
            grid.addWidget(card, n // cols, n % cols)
            box = QVBoxLayout(card)
            box.setContentsMargins(14, 14, 14, 14)
            author = item if users else item["creator"]
            url = item.get("face" if users else "pic")
            image = QLabel(author["name"][:1], alignment=Qt.AlignCenter)
            image.setFixedHeight(84 if users else 138)
            image.setStyleSheet(
                "background:#F7F8FA;border-radius:12px;color:#FF2C55;font-size:22px"
            )
            box.addWidget(image)
            if url:
                self.targets.setdefault(url, []).append(image)
                self.covers.get(url)
            if users:
                meta = f"{item['fans']} 粉丝   ·   {item['videos']} 作品"
            else:
                key = item["bvid"]
                self.videos[key] = item
                title = item["title"]
                check = QCheckBox(
                    check_text(title, card, max(140, self.width() // cols - 90))
                )
                check.setToolTip(title)
                check.toggled.connect(lambda on, k=key: self.toggle(k, on))
                self.checks.append(check)
                box.addWidget(check)
                meta = f"{item['play']} 播放   ·   {duration(item['duration'])}"
            link = QPushButton(
                check_text(author["name"], card, 164) + "  ↗", objectName="action"
            )
            link.setToolTip(str(author["mid"]))
            link.clicked.connect(lambda _, uid=author["mid"]: self.host.open_space(uid))
            box.addWidget(link, 0, Qt.AlignLeft)
            box.addWidget(QLabel(meta, objectName="muted"))
        self.scroll.setWidget(body)
        self.scroll.verticalScrollBar().setValue(0)
        self.empty.label.setText("没有找到相关内容")
        self.empty.setVisible(not items)
        self.scroll.setVisible(bool(items))
        self.sync()

    def paint_cover(self, url, pix):
        for label in self.targets.get(url, []):
            label.setPixmap(
                pix.scaled(
                    246, label.height(), Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )

    def toggle(self, key, on):
        (self.selected.add if on else self.selected.discard)(key)
        self.sync()

    def select(self, on):
        for check in self.checks:
            check.setChecked(on)

    def sync(self):
        free = self.request.pending is None
        self.go.setEnabled(free)
        self.prev.setEnabled(free and self.page > 1)
        self.next.setEnabled(free and self.more)
        self.batch.setEnabled(bool(self.selected))
        self.all.setChecked(
            bool(self.videos) and len(self.selected) == len(self.videos)
        )
        for control in (self.quality, self.all, self.batch):
            control.setVisible(bool(self.videos))
        self.info.setText(
            f"第 {self.page} 页   ·   已选 {len(self.selected)} 个视频"
            if self.videos
            else (f"第 {self.page} 页" if self.criteria else "")
        )


def check_text(value, widget, width):
    return (
        widget.fontMetrics().elidedText(value, Qt.ElideRight, width).replace("&", "&&")
    )

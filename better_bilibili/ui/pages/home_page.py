from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QRadialGradient
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..sidebar import LOGO, icon, paths
from ..surfaces import shadow

LINK = "M10 13Q13 16 16 13L21 8A4 4 0 0 0 15 2L11 6M14 11Q11 8 8 11L3 16A4 4 0 0 0 9 22L13 18"
STAR = "M10 4Q11 13 19 14Q11 15 10 23Q9 15 1 14Q9 13 10 4ZM19 1V8M15.5 4.5H22.5"
DRIVE = "M2 14L5 5H19L22 14V20H2ZM2 14H22M6 17H7M10 17H11"
CLOCK = "M22 12A10 10 0 1 1 2 12A10 10 0 1 1 22 12M12 6V12L16 14"
PINK = "#FF3764"
VIOLET = "#9057F7"
ACTIONS = [
    (1, "搜索用户", "通过用户名或 UID 查找创作者", "Ctrl+K", paths[1], PINK, "#FFEDF2"),
    (2, "解析链接", "解析分享链接，一键下载视频", "Ctrl+L", LINK, "#6068ED", "#EEEEFF"),
    (4, "推荐视频", "浏览 B站推荐流内容", "Ctrl+4", STAR, VIOLET, "#F3EDFF"),
    (7, "收藏视频", "查看账号收藏的视频内容", "", paths[6], PINK, "#FFEDF2"),
]
METRICS = [
    ("已下载", "M3 5H15V19H3ZM15 10L22 6V18L15 14", PINK),
    ("占用空间", DRIVE, VIOLET),
    ("今日下载", "M12 3V16M6 10L12 16L18 10M3 16V21H21V16", "#7861F6"),
    ("最近记录", CLOCK, "#20AD80"),
]


def glyph(path, color, size):
    label = QLabel()
    label.setPixmap(icon(path, color).pixmap(size, size))
    label.setAlignment(Qt.AlignCenter)
    return label


class ShortcutCard(QPushButton):
    def __init__(self, action, open_page):
        index, title, subtitle, key, path, color, tint = action
        super().__init__(objectName="shortcutCard")
        if index == 2:
            self.setToolTip("在首页按 Ctrl+V 粘贴并解析链接")
        self.shade = shadow(self)
        self.setAccessibleName(title)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(120)
        self.setMaximumHeight(164)
        self.clicked.connect(lambda: open_page(index))
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 15, 22, 15)
        box.setSpacing(3)
        top = QHBoxLayout()
        image = glyph(path, color, 23)
        image.setFixedSize(42, 42)
        image.setStyleSheet(
            f"background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {tint},stop:1 white);border:1px solid {tint};border-radius:13px"
        )
        top.addWidget(image)
        top.addStretch()
        if key:
            top.addWidget(QLabel(key, objectName="keycap"), 0, Qt.AlignVCenter)
        box.addLayout(top)
        box.addStretch(2)
        heading = QHBoxLayout()
        heading.addWidget(QLabel(title, objectName="shortcutTitle"))
        self.arrow = glyph("M5 19L19 5M6 5H19V18", "#95959D", 13)
        self.arrow.hide()
        heading.addWidget(self.arrow)
        heading.addStretch()
        box.addLayout(heading)
        box.addWidget(QLabel(subtitle, objectName="homeMuted"))
        box.addStretch(1)
        for label in self.findChildren(QLabel):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)

    def enterEvent(self, event):
        self.arrow.show()
        self.shade.setBlurRadius(40)
        self.shade.setColor(QColor(35, 29, 60, 49))
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.arrow.hide()
        self.shade.setBlurRadius(28)
        self.shade.setColor(QColor(32, 30, 52, 20))
        super().leaveEvent(event)


class HomePage(QWidget):
    def __init__(self, open_page, db):
        super().__init__()
        self.db = db
        self.latest = ""
        self.setObjectName("homePage")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(38, 0, 38, 0)
        content = QWidget()
        content.setMaximumWidth(866)
        outer.addWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 20, 0, 4)
        layout.setSpacing(0)
        layout.addStretch(3)
        self.badge = QLabel("●  就绪", objectName="ready")
        layout.addWidget(self.badge, 0, Qt.AlignHCenter)
        layout.addSpacing(20)
        title = QHBoxLayout()
        title.setSpacing(14)
        title.addStretch()
        title.addWidget(glyph(LOGO, "#1D1D20", 36))
        title.addWidget(QLabel("Better-Bilibili", objectName="heroTitle"))
        title.addStretch()
        layout.addLayout(title)
        layout.addSpacing(6)
        for line in ("搜索用户、粘贴链接、浏览推荐", "一站式视频解析与下载"):
            layout.addWidget(
                QLabel(line, objectName="heroSubtitle"), 0, Qt.AlignHCenter
            )
        layout.addSpacing(18)
        grid = QGridLayout()
        grid.setSpacing(12)
        for i, action in enumerate(ACTIONS):
            grid.addWidget(ShortcutCard(action, open_page), i // 2, i % 2)
        layout.addLayout(grid, 12)
        layout.addSpacing(18)
        stats = QHBoxLayout()
        stats.setSpacing(11)
        self.values = []
        for i, (label, path, color) in enumerate(METRICS):
            card = QFrame(objectName="statCard")
            card.setMinimumHeight(104)
            card.setMaximumHeight(132)
            col = QVBoxLayout(card)
            col.setContentsMargins(10, 10, 10, 10)
            col.setSpacing(2)
            shadow(card)
            mark = glyph(path, color, 18)
            mark.setFixedSize(35, 35)
            mark.setStyleSheet("border:1px solid #E6E6E9;border-radius:11px")
            col.addWidget(mark, 0, Qt.AlignHCenter)
            value = QLabel(objectName="statValue" if i < 3 else "recentValue")
            value.setTextFormat(Qt.PlainText)
            value.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            self.values.append(value)
            for widget in (value, QLabel(label, objectName="homeMuted")):
                widget.setAlignment(Qt.AlignCenter)
                col.addWidget(widget)
            stats.addWidget(card, 1)
        layout.addLayout(stats, 5)
        hint = QHBoxLayout()
        hint.setSpacing(8)
        hint.addStretch()
        hint.addWidget(QLabel("Ctrl+K", objectName="keycap"))
        hint.addWidget(QLabel("打开搜索用户", objectName="homeMuted"))
        hint.addStretch()
        layout.addSpacing(21)
        layout.addLayout(hint)
        layout.addStretch(2)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(60000)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#F8F9FB"))
        for x, color in [(0.5, "#F9EAF0"), (0.26, "#ECEAF7"), (0.8, "#ECF4F2")]:
            glow = QRadialGradient(
                self.width() * x,
                self.height() * (0.18 if x == 0.5 else 0.66),
                self.width() * 0.35,
            )
            glow.setColorAt(0, QColor(color))
            glow.setColorAt(1, QColor(248, 249, 251, 0))
            painter.fillRect(self.rect(), glow)
        painter.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self.elide)

    def elide(self):
        label = self.values[-1]
        label.setText(
            label.fontMetrics().elidedText(
                self.latest, Qt.ElideRight, max(1, label.width() - 4)
            )
        )

    def refresh(self):
        count, size, today = (
            self.db.execute("""SELECT count(*),coalesce(sum(size_bytes),0),
    count(CASE WHEN date(completed_at,'unixepoch','localtime')=date('now','localtime') THEN 1 END)
    FROM DownloadTask WHERE status='completed'""").fetchone()
        )
        recent = self.db.execute("""SELECT title FROM (
    SELECT v.title,d.completed_at AS stamp,d.id AS seq FROM DownloadTask d JOIN Video v USING(bvid) WHERE d.status='completed'
    UNION ALL SELECT title,detected_at,rowid FROM Video WHERE source='monitor'
    ) ORDER BY stamp DESC,seq DESC LIMIT 1""").fetchone()
        space = (
            f"{size / 1024**3:.2f} GB"
            if size >= 1024**3
            else f"{size / 1024**2:.1f} MB"
            if size
            else "0 MB"
        )
        for widget, text in zip(
            self.values[:3], (f"{count} 个", space, f"{today} 个"), strict=True
        ):
            widget.setText(text)
        self.latest = recent[0] if recent and recent[0] else "暂无记录"
        self.values[-1].setToolTip(self.latest)
        self.elide()

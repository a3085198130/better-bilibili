from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

names = [
    "首页",
    "搜索",
    "用户主页",
    "直播",
    "推荐视频",
    "我的下载",
    "点赞视频",
    "收藏视频",
    "通知",
    "好友",
    "监控",
    "设置",
]
paths = [
    "M3 10L12 3L21 10V21H15V14H9V21H3Z",
    "M16 16L22 22M18 10A8 8 0 1 1 2 10A8 8 0 1 1 18 10",
    "M16 7A4 4 0 1 1 8 7A4 4 0 1 1 16 7M4 21Q4 14 12 14T20 21",
    "M4 5Q-2 12 4 19M20 5Q26 12 20 19M9 8L16 12L9 16Z",
    "M2 6H22V20H2ZM2 11H22M6 6L9 11M13 6L16 11",
    "M12 3V16M6 10L12 16L18 10M3 16V21H21V16",
    "M12 21L3 12C-2 4 8 0 12 7C16 0 26 4 21 12Z",
    "M5 3H19V22L12 17L5 22Z",
    "M3 18Q6 15 6 9C6 1 18 1 18 9Q18 15 21 18ZM10 21H14",
    "M12 7A4 4 0 1 1 4 7A4 4 0 1 1 12 7M2 21Q8 8 15 21M16 4Q23 8 16 12M18 15L22 21",
    "M2 12H7L10 3L15 21L18 12H22",
    "M2 6H8M12 6H22M2 18H14M18 18H22M9 3V9M15 15V21",
]


def icon(path, color="#FF2C55"):
    pix = QPixmap()
    pix.loadFromData(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="72" height="72" viewBox="0 0 24 24"><path d="{path}" stroke="{color}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" fill="none"/></svg>'.encode(),
        "SVG",
    )
    return QIcon(pix)


LOGO = "M7 2L12 7L17 2M5 7H19Q22 7 22 10V18Q22 21 19 21H5Q2 21 2 18V10Q2 7 5 7ZM8 12V15M16 12V15"


paths[4] = "M10 4Q11 13 19 14Q11 15 10 23Q9 15 1 14Q9 13 10 4ZM19 1V8M15.5 4.5H22.5"
paths[5] = "M2 6Q2 4 4 4H9L12 7H20V10M2 6V20H20L23 10H7L5 15"
paths[7] = "M12 2L15 8L22 10L17 15L18 22L12 19L6 22L7 15L2 10L9 8Z"
paths[11] = (
    "M10 2H14L15 5L18 6L21 6L23 10L20 12L21 15L22 17L19 20L16 19L14 22H10L8 19L5 20L2 17L4 14V10L1 9L3 5L7 6L9 5ZM16 12A4 4 0 1 1 8 12A4 4 0 1 1 16 12"
)


class Sidebar(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("sidebar")
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 0, 14, 0)
        box.setSpacing(0)

        self.brand = QPushButton(objectName="brand")
        self.brand.setFixedHeight(78)
        self.brand.setAccessibleName("Better-Bilibili 首页")
        brand = QHBoxLayout(self.brand)
        brand.setContentsMargins(6, 0, 0, 0)
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(icon(LOGO, "#1D1D20").pixmap(24, 24))
        logo.setFixedWidth(28)
        brand.addWidget(logo)
        self.caption = QWidget()
        labels = QVBoxLayout(self.caption)
        labels.setContentsMargins(0, 0, 0, 0)
        labels.setSpacing(2)
        labels.setAlignment(Qt.AlignVCenter)
        labels.addWidget(QLabel("Better-Bilibili", objectName="brandName"))
        labels.addWidget(QLabel("本地媒体工作台", objectName="subtitle"))
        brand.addWidget(self.caption)
        for child in self.brand.findChildren(QWidget):
            child.setAttribute(Qt.WA_TransparentForMouseEvents)
        box.addWidget(self.brand)

        row = QHBoxLayout()
        self.heading = QLabel("导航", objectName="heading")
        row.addWidget(self.heading)
        row.addStretch()
        self.toggle = QPushButton(objectName="toggle")
        self.toggle.setFixedSize(38, 34)
        self.toggle.setIconSize(QSize(18, 18))
        self.toggle.clicked.connect(lambda: self.collapse(not self.small))
        row.addWidget(self.toggle)
        box.addLayout(row)
        box.addSpacing(6)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        menu = QVBoxLayout(inner)
        menu.setContentsMargins(0, 0, 0, 0)
        menu.setSpacing(4)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for i, name in enumerate(names):
            button = QPushButton(objectName="navItem")
            button.setCheckable(True)
            button.setAccessibleName(name)
            button.setToolTip(name)
            button.setFixedHeight(42)
            button.setIconSize(QSize(18, 18))
            button.setIcon(icon(paths[i], "#6B7280"))
            self.group.addButton(button, i)
            menu.addWidget(button)
        self.monitor_dot = QLabel(self.group.button(10))
        self.monitor_dot.setFixedSize(8, 8)
        self.monitor_dot.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.monitor_dot.hide()
        self.unread = QLabel(self.group.button(8))
        self.unread.setFixedSize(9, 9)
        self.unread.setStyleSheet("background:#EF4444;border-radius:4px;")
        self.unread.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.unread.hide()
        self.group.idToggled.connect(self._highlight)
        menu.addStretch()
        self.scroll.setWidget(inner)
        box.addWidget(self.scroll, 1)

        self.account = footer = QPushButton(objectName="footer")
        footer.setFixedHeight(68)
        status = QHBoxLayout(footer)
        status.setContentsMargins(6, 0, 8, 0)
        status.setSpacing(10)
        self.badge = QLabel()
        self.badge.setFixedSize(30, 30)
        self.badge.setTextFormat(Qt.PlainText)
        self.badge.setAlignment(Qt.AlignCenter)
        self.username = QLabel(objectName="username")
        self.username.setTextFormat(Qt.PlainText)
        self.username.setMinimumWidth(0)
        self.dot = QLabel(objectName="dot")
        self.dot.setFixedSize(8, 8)
        status.addWidget(self.badge)
        status.addWidget(self.username, 1)
        status.addWidget(self.dot)
        for child in footer.findChildren(QWidget):
            child.setAttribute(Qt.WA_TransparentForMouseEvents)
        box.addWidget(footer)
        self.small = False
        self.set_account("")
        for button in self.findChildren(QPushButton):
            button.setCursor(Qt.PointingHandCursor)
        self.collapse(False)

    def set_account(self, name):
        self.name = name
        self.username.setText(
            self.username.fontMetrics().elidedText(name or "未登录", Qt.ElideRight, 95)
        )
        self.account.setToolTip(name or "未登录 · 点击登录")
        self.account.setAccessibleName(name or "未登录，点击登录")
        self.dot.setVisible(bool(name) and not self.small)
        self.badge.clear()
        if name:
            self.badge.setStyleSheet(
                "background:#FFE5EC;color:#FF2C55;border-radius:15px;font-size:17px;font-weight:600"
            )
            self.badge.setText(name[0].upper())
        else:
            self.badge.setStyleSheet("background:#F1F3F6;border-radius:15px")
            self.badge.setPixmap(icon(paths[2], "#929AAA").pixmap(21, 21))

    def _highlight(self, index, active):
        button = self.group.button(index)
        button.setObjectName("navActive" if active else "navItem")
        button.setIcon(icon(paths[index], "#FF2C55" if active else "#6B7280"))
        self._refresh(button)

    @staticmethod
    def _refresh(button):
        button.style().unpolish(button)
        button.style().polish(button)
        button.update()

    def select(self, index):
        button = self.group.button(index)
        button.setChecked(True)
        self.scroll.ensureWidgetVisible(button, 0, 4)

    def collapse(self, small):
        self.monitor_dot.move(32 if small else 145, 8 if small else 17)
        self.unread.move(31 if small else 145, 8)
        self.small = small
        self.setFixedWidth(68 if small else 200)
        self.layout().setContentsMargins(10 if small else 14, 0, 10 if small else 22, 0)
        for label in (self.caption, self.heading, self.username):
            label.setVisible(not small)
        self.dot.setVisible(bool(self.name) and not small)
        hint = "展开导航" if small else "收起导航"
        self.toggle.setToolTip(hint)
        self.toggle.setAccessibleName(hint)
        arrow = "M3 3H21V21H3ZM10 3V21" + (
            "M14 8L18 12L14 16" if small else "M18 8L14 12L18 16"
        )
        self.toggle.setIcon(icon(arrow, "#6B7280"))
        for i, name in enumerate(names):
            button = self.group.button(i)
            button.setText("" if small else "  " + name)
            button.setProperty("compact", small)
            self._refresh(button)

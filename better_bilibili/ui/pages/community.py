import json
from datetime import datetime

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...core import discovery
from .common import Empty, Request
from .table import Table


class Live(QWidget):
    def __init__(self, window):
        super().__init__()
        self.host = window
        self.query = Request(self, window.network, self.found, self.error)
        self.poll = Request(self, window.network, self.checked, self.error)
        row = window.db.execute(
            "SELECT value FROM AppConfig WHERE key='live_rooms'"
        ).fetchone()
        self.saved = json.loads(row[0]) if row else {}
        self.preview = {}
        box = QVBoxLayout(self)
        bar = QHBoxLayout()
        box.addLayout(bar)
        self.mode = QComboBox()
        self.mode.addItems(["直播间号", "UP主 UID"])
        self.field = QLineEdit(placeholderText="输入数字查询直播间")
        search = QPushButton("查询", objectName="primary")
        search.clicked.connect(self.lookup)
        self.field.returnPressed.connect(self.lookup)
        reload = QPushButton("刷新监控")
        reload.clicked.connect(self.refresh)
        for w in (self.mode, self.field, search, reload):
            bar.addWidget(w)
        self.message = QLabel(objectName="muted")
        box.addWidget(self.message)
        self.table = Table(
            {"主播": 124, "房间标题": 0, "状态": 84, "人气": 86, "操作": 182}
        )
        box.addWidget(self.table, 1)
        self.empty = Empty("查询直播间后可加入监控，开播时会收到提醒")
        box.addWidget(self.empty, 1)
        self.timer = QTimer(self, interval=120000)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        window.monitor.changed.connect(self.sync)
        self.sync()
        QTimer.singleShot(0, self.refresh)

    def sync(self):
        if self.host.monitor.paused:
            self.poll.pending = None
            self.message.setText("自动监控已暂停")
        else:
            self.message.setText(
                f"已监控 {len(self.saved)} 个直播间   ·   每 2 分钟检测一次"
            )
        self.render()

    def lookup(self):
        value = self.field.text().strip()
        if not value.isdecimal() or len(value) > 18 or not int(value):
            self.error("请输入有效的房间号或 UID")
            return
        self.message.setText("正在查询…")
        if self.mode.currentIndex():
            self.query.start(discovery.rooms, [int(value)])
        else:
            self.query.start(discovery.rooms, [], int(value))

    def found(self, data):
        if self.saved.keys() & data.keys():
            self.poll.pending = None
            self.preview = {}
            self.checked(data)
        else:
            self.preview = data
            self.sync()

    def error(self, message):
        self.message.setText(message)

    def refresh(self):
        if (
            self.saved
            and not self.host.monitor.paused
            and not self.poll.pending
            and not self.host.exiting
        ):
            self.poll.start(discovery.rooms, list(self.saved))

    def checked(self, data):
        alerts = []
        for uid, item in data.items():
            if uid not in self.saved:
                continue
            if self.saved[uid]["status"] != 1 and item["status"] == 1:
                alerts.append((uid, f"{item['name']} 开播了 · {item['title']}"))
            self.saved[uid] = item
        self.persist(alerts)
        for _, message in alerts:
            self.host.monitor.notification.emit(message)
        self.host.update_monitor()

    def toggle(self, uid):
        self.poll.pending = None
        if uid in self.saved:
            self.saved.pop(uid)
        else:
            self.saved[uid] = self.preview[uid]
        self.preview.pop(uid, None)
        self.persist([])

    def persist(self, alerts):
        with self.host.db as db:
            db.execute(
                "INSERT OR REPLACE INTO AppConfig VALUES('live_rooms',?)",
                (json.dumps(self.saved),),
            )
            db.executemany("INSERT INTO Notification(uid,message) VALUES(?,?)", alerts)
        self.sync()
        self.host.update_monitor()

    def render(self):
        rows = self.preview | self.saved
        self.empty.setVisible(not rows)
        self.table.setVisible(bool(rows))
        self.table.setRowCount(len(rows))
        for r, (uid, item) in enumerate(rows.items()):
            self.table.cell(r, 0, item["name"])
            self.table.cell(r, 1, f"{item['title']}\n房间 {item['room']}")
            self.table.cell(
                r, 2, {1: "直播中", 2: "轮播"}.get(item["status"], "未开播")
            )
            self.table.cell(r, 3, item["online"])
            self.table.actions(
                r,
                4,
                [
                    (
                        "打开直播间",
                        lambda room=item["room"]: QDesktopServices.openUrl(
                            QUrl(f"https://live.bilibili.com/{room}")
                        ),
                    ),
                    (
                        "取消监控" if uid in self.saved else "添加监控",
                        lambda k=uid: self.toggle(k),
                    ),
                ],
            )


class Friends(QWidget):
    def __init__(self, window):
        super().__init__()
        self.host = window
        self.request = Request(self, window.network, self.loaded, self.error)
        self.following = []
        self.page = 1
        self.more = False
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.types = QComboBox()
        self.types.addItems(["本地监控", "我的关注"])
        self.types.currentIndexChanged.connect(self.start)
        self.prev = QPushButton("上一页")
        self.next = QPushButton("下一页")
        self.prev.clicked.connect(lambda: self.fetch(self.page - 1))
        self.next.clicked.connect(lambda: self.fetch(self.page + 1))
        self.refresh = QPushButton("刷新", objectName="primary")
        self.refresh.clicked.connect(self.start)
        self.info = QLabel(objectName="muted")
        for w in (self.types, self.info, self.prev, self.next, self.refresh):
            bar.addWidget(w)
        self.table = Table(
            {"UP 主": 154, "UID": 128, "最近投稿 / 检测": 0, "操作": 190}
        )
        layout.addWidget(self.table, 1)
        self.empty = Empty("", "登录账号", lambda: window.login_dialog.begin())
        layout.addWidget(self.empty, 1)
        window.monitor.changed.connect(self.render)
        self.reset()

    def reset(self):
        self.request.pending = None
        self.following = []
        self.more = False
        self.page = 1
        self.message = ""
        self.render()

    def start(self):
        self.reset()
        if self.types.currentIndex() and self.host.account:
            self.fetch(1)

    def fetch(self, page):
        self.page = page
        self.message = "正在读取关注列表…"
        self.following = []
        self.request.start(discovery.browse, "following", self.host.account.uid, page)
        self.render()

    def loaded(self, result):
        self.following, self.more = result
        self.message = ""
        self.render()

    def error(self, message):
        self.message = message
        self.render()

    def render(self):
        remote = self.types.currentIndex()
        login = remote and not self.host.account
        rules = {
            uid: (name, enabled, checked, error, title)
            for uid, name, enabled, checked, error, title in self.host.db.execute(
                """SELECT r.uid,r.name,r.enabled,r.last_check_time,r.error,v.title FROM MonitorRule r LEFT JOIN Video v ON v.bvid=r.last_seen_bvid"""
            )
        }
        people = (
            self.following
            if remote
            else [{"mid": k, "name": v[0]} for k, v in rules.items()]
        )
        self.empty.button.setVisible(bool(login))
        self.empty.label.setText(
            "请先登录 B站账号"
            if login
            else self.message
            or (
                "当前没有关注的 UP 主"
                if remote
                else "在用户主页开始监控后，作者会显示在这里"
            )
        )
        self.empty.setVisible(not people)
        self.table.setVisible(bool(people))
        self.table.setRowCount(len(people))
        self.info.setText(f"第 {self.page} 页" if remote else f"{len(people)} 位作者")
        for w in (self.prev, self.next):
            w.setVisible(bool(remote))
        self.prev.setEnabled(self.page > 1 and not self.request.pending)
        self.next.setEnabled(self.more and not self.request.pending)
        for r, p in enumerate(people):
            uid = int(p["mid"])
            self.table.cell(r, 0, p["name"])
            self.table.cell(r, 1, uid)
            status = "暂无本地更新记录"
            if uid in rules:
                _, enabled, stamp, error, title = rules[uid]
                status = error or title or ("检测正常" if stamp else "等待检测")
                if stamp:
                    status += "\n" + datetime.fromtimestamp(stamp).strftime(
                        "%Y-%m-%d %H:%M"
                    )
                if not enabled or self.host.monitor.paused:
                    status = "已暂停 · " + status
                action = ("取消监控", lambda k=uid: self.host.monitor.remove(k))
            else:
                action = (
                    "开始监控",
                    lambda k=uid, c=p: self.host.monitor.save(
                        k,
                        self.host.cfg.data["monitor_interval"],
                        self.host.cfg.data["default_quality"],
                        creator=c,
                    ),
                )
            self.table.cell(r, 2, status)
            self.table.actions(
                r, 3, [("进入主页", lambda k=uid: self.host.open_space(k)), action]
            )

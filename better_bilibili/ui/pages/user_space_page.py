from PySide6.QtCore import QSize, Qt, Slot
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from ...core.user_space import explain
from ...workers.parse_worker import ParseWorker
from ..sidebar import icon, paths
from .uploader import Uploader

COPY = "M8 8H21V21H8ZM4 15H3V3H15V4"
GRID = "M3 3H21V21H3ZM12 3V21M3 12H21"
DOWN = "M12 3V16M6 10L12 16L18 10M3 16V21H21V16"
RELOAD = "M20 10A8 8 0 1 0 19 16M20 4V10H14"


def compact(value):
    if value is None:
        return "—"
    if not isinstance(value, (int, float)):
        return str(value)
    for size, unit in ((10000, "w"), (1000, "k")):
        if value >= size:
            return f"{value / size:.1f}".removesuffix(".0") + unit
    return str(value)


class UserSpacePage(Uploader):
    def __init__(self, manager, monitor):
        super().__init__(manager)
        self.monitor = monitor
        self.tab = 0
        self.groups = []
        self.local = []
        self.pending = None
        self.following = None
        self.search.setObjectName("primary")
        self.grid.setColumnCount(9)
        self.grid.setHorizontalHeaderLabels(
            [
                "选择",
                "封面",
                "标题",
                "BV 号",
                "时长",
                "发布时间",
                "状态",
                "播放量",
                "操作",
            ]
        )
        self.grid.setColumnWidth(7, 80)
        self.grid.setColumnWidth(8, 72)
        while self.profile.count():
            self.profile.takeAt(0)
        self.profile.setContentsMargins(20, 22, 20, 22)
        self.profile.setSpacing(16)
        self.profile.addWidget(self.avatar)
        self.avatar.setFixedSize(86, 86)
        self.avatar.setStyleSheet(
            "background:#FFF0F3;color:#FF2C55;border:2px solid #DCCDD7;border-radius:43px;font-size:26px"
        )
        identity = QVBoxLayout()
        identity.setSpacing(10)
        self.bio.setObjectName("creatorName")
        self.bio.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        identity.addWidget(self.bio)
        buttons = QHBoxLayout()
        self.copy = QPushButton(objectName="uidPill")
        self.copy.setIcon(icon(COPY, "#81818C"))
        self.copy.setLayoutDirection(Qt.RightToLeft)
        self.copy.clicked.connect(self.copy_uid)
        self.follow = QPushButton(objectName="spacePill")
        self.follow.clicked.connect(self.toggle_follow)
        self.watch.clicked.connect(self.toggle_watch)
        for button in (self.copy, self.follow, self.watch):
            buttons.addWidget(button)
        buttons.addStretch()
        identity.addLayout(buttons)
        self.profile.addLayout(identity, 1)
        self.metrics.hide()
        self.stats = QHBoxLayout()
        self.stats.setSpacing(10)
        self.numbers = []
        for label in ("作品", "粉丝", "关注", "获赞"):
            value = QLabel(objectName="spaceMetric")
            if self.numbers:
                divider = QLabel()
                divider.setFixedSize(1, 18)
                divider.setStyleSheet("background:#EAEBEF")
                self.stats.addWidget(divider)
            self.stats.addWidget(value)
            self.numbers.append((value, label))
        self.profile.addLayout(self.stats)
        self.actions.removeWidget(self.message)
        self.layout().insertWidget(3, self.message)
        self.actions.removeWidget(self.reload)
        self.tabs = QButtonGroup(self)
        self.message.setObjectName("muted")
        for i, (name, path) in enumerate(
            [("作品", GRID), ("合集", paths[5]), ("喜欢", paths[6])]
        ):
            btn = QPushButton(name, objectName="spaceTab")
            btn.setCheckable(True)
            btn.setIcon(icon(path, "#747482"))
            self.tabs.addButton(btn, i)
            self.actions.addWidget(btn)
        self.tabs.idClicked.connect(self.switch)
        self.tabs.button(0).setChecked(True)
        self.actions.addStretch()
        self.reload.clicked.disconnect()
        self.reload.clicked.connect(self.reload_current)
        self.reload.setIcon(icon(RELOAD, "#747482"))
        self.multi = QPushButton("选择作品")
        self.multi.setCheckable(True)
        self.multi.toggled.connect(self.selection_mode)
        self.every = QPushButton("下载全部", objectName="primary")
        self.every.setIcon(icon(DOWN, "white"))
        self.every.clicked.connect(self.download_all)
        for b in (self.reload, self.multi, self.every):
            self.actions.addWidget(b)
        self.group_box = QComboBox()
        self.group_box.activated.connect(self.choose_group)
        self.group_box.hide()
        self.layout().insertWidget(self.layout().indexOf(self.grid), self.group_box)
        self.selection_mode(False)
        self.monitor.changed.connect(self.sync_watch)
        self.lock(False)

    def selection_mode(self, on):
        self.grid.setColumnHidden(0, not on)
        self.fit_table()
        self.multi.setText("退出选择" if on else "选择作品")
        for w in (self.all, self.clear_selection, self.count, self.download):
            w.setVisible(on)
        if not on:
            self.select(False)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_table()

    def fit_table(self):
        narrow = self.width() < 860
        widths = (
            (42, 76, 0, 124, 58, 94, 65, 64, 64)
            if narrow
            else (48, 106, 0, 134, 68, 108, 78, 80, 72)
        )
        self.grid.setIconSize(QSize(66, 42) if narrow else QSize(92, 54))
        for col, width in enumerate(widths):
            if width:
                self.grid.setColumnWidth(col, width)
        self.grid.setColumnHidden(6, narrow)
        self.grid.fit_columns()
        self.profile.setSpacing(8 if narrow else 16)
        self.stats.setSpacing(4 if narrow else 10)
        self.format_stats()

    def format_stats(self):
        separator = "<br>" if self.width() < 880 else " "
        for widget, label in self.numbers:
            number = widget.property("amount") or "—"
            widget.setAlignment(Qt.AlignCenter)
            widget.setText(
                f'<b>{number}</b>{separator}<span style="color:#888891;font-size:14px">{label}</span>'
            )

    def copy_uid(self):
        QApplication.clipboard().setText(str(self.uid))
        self.message.setText("已复制 UID")

    def sync_watch(self):
        if not self.uid:
            return
        row = self.manager.db.execute(
            "SELECT enabled FROM MonitorRule WHERE uid=?", (self.uid,)
        ).fetchone()
        active = bool(row and row[0])
        self.watch.setObjectName("stopWatch" if active else "spacePill")
        self.watch.setText("不再监控" if active else "开始监控")
        self.watch.setIcon(
            icon(
                paths[8] + ("M2 2L22 22" if active else ""),
                "#FF385D" if active else "#757581",
            )
        )
        self.watch.style().unpolish(self.watch)
        self.watch.style().polish(self.watch)

    def toggle_watch(self):
        uid = self.uid
        row = self.manager.db.execute(
            "SELECT enabled FROM MonitorRule WHERE uid=?",
            (uid,),
        ).fetchone()
        if row and row[0]:
            self.monitor.remove(uid)
            self.message.setText("已停止监控并删除规则")
        else:
            cfg = self.manager.cfg.data
            if row:
                self.monitor.set_enabled(uid, True)
            else:
                self.monitor.save(
                    uid,
                    cfg["monitor_interval"],
                    self.quality.currentText(),
                    creator=self.creator,
                )
            self.message.setText(
                "已保存规则，后台监控当前已暂停"
                if self.monitor.paused
                else "已恢复监控"
                if row
                else "已开始监控，首次仅建立基线，此后新投稿自动下载"
            )

    def show_follow(self, status):
        self.following = status
        self.follow.setText(
            "已关注"
            if status
            else "未关注"
            if status is False or not self.window().sidebar.name
            else "查询关注"
        )
        self.follow.setIcon(
            icon(paths[2] + ("M16 10L18 12L22 8" if status else ""), "#73737D")
        )

    def toggle_follow(self):
        if not self.window().sidebar.name:
            self.message.setText("请先登录后关注 UP 主")
            self.window().login_dialog.begin()
            return
        if (
            self.following
            and QMessageBox.question(self, "取消关注", f"确认取消关注 UID {self.uid}？")
            != QMessageBox.Yes
        ):
            return
        self.run_job(
            self.uid,
            action="relation",
            target=None if self.following is None else not self.following,
        )

    def lock(self, on):
        self.busy(on)
        for button in [
            *self.tabs.buttons(),
            self.multi,
            self.follow,
            self.watch,
            self.group_box,
        ]:
            button.setEnabled(not on and bool(self.uid))
        self.every.setEnabled(
            not on
            and bool(self.items)
            and (bool(self.tab) or not getattr(self, "creator", {}).get("warning"))
        )
        self.grid.setEnabled(not on)
        self.download.setEnabled(not on and bool(self.selected))

    def run_job(self, value, page=1, order="pubdate", action="space", target=None):
        if self.pending:
            return
        self.lock(True)
        self.message.setText(
            "正在读取数据…" if action != "relation" else "正在更新关注状态…"
        )
        worker = ParseWorker(
            value,
            page,
            order,
            self,
            action=action,
            logged=bool(self.window().sidebar.name),
            target=target,
        )
        self.pending = worker
        self.parsers.add(worker)
        worker.progress.connect(self.message.setText)
        worker.parsed.connect(self.receive)
        worker.failed.connect(self.error)
        worker.finished.connect(self.release)
        worker.start()

    def start(self):
        self.run_job(
            self.input.text(), 1, ["pubdate", "click"][self.order.currentIndex()]
        )

    def load(self, value, page, order):
        if self.tab:
            self.render_local(page)
        else:
            self.run_job(value, page, order)

    def switch(self, index):
        if self.pending or not self.uid:
            return
        self.tab = index
        self.tabs.button(index).setChecked(True)
        self.clear_rows()
        if index == 2 and not self.window().sidebar.name:
            self.message.setText("请先登录后查看喜欢的视频。")
            return
        self.run_job(
            self.uid,
            1,
            ["pubdate", "click"][self.order.currentIndex()],
            ["space", "groups", "likes"][index],
        )

    def reload_current(self):
        self.switch(self.tab)

    def clear_rows(self):
        self.select(False)
        self.videos.clear()
        self.items = {}
        self.grid.setRowCount(0)
        self.groups = []
        self.local = []
        self.group_box.hide()
        self.page = self.pages = 0
        self.number.clear()
        self.lock(False)

    def account_changed(self):
        if not self.uid and not self.pending:
            return
        if self.pending:
            self.pending.requestInterruption()
            self.pending = None
            self.lock(False)
        self.show_follow(None)
        self.tabs.button(2).setText("喜欢")
        if self.tab == 2:
            self.clear_rows()
            self.message.setText("账号已切换，请重新加载喜欢的视频。")

    @Slot(str)
    def error(self, message):
        if self.sender() is not self.pending:
            return
        self.pending = None
        self.lock(False)
        self.message.setText(explain(message))

    @Slot(object)
    def receive(self, result):
        if self.sender() is not self.pending:
            return
        action = self.pending.action
        self.pending = None
        self.lock(False)
        if action == "space":
            if self.tab:
                self.clear_rows()
            self.tab = 0
            self.tabs.button(0).setChecked(True)
            self.render(result)
        elif action == "relation":
            self.show_follow(result)
            self.message.setText("已关注该 UP 主" if result else "当前未关注该 UP 主")
        elif action == "all":
            self.enqueue_rows(result)
        else:
            self.groups = result
            self.group_box.clear()
            self.group_box.addItem("全部合集与系列")
            for title, rows in self.groups:
                self.group_box.addItem(f"{title}  ·  {len(rows)}")
            self.group_box.setVisible(self.tab == 1 and bool(result))
            self.choose_group(0)

    def choose_group(self, index):
        groups = self.groups if index == 0 else [self.groups[index - 1]]
        self.local = list({v["bvid"]: v for _, rows in groups for v in rows}.values())
        self.select(False)
        self.videos.clear()
        self.render_local(1)

    def render_local(self, page):
        self.render(
            (
                self.uid,
                page,
                self.sort,
                self.creator,
                self.local[(page - 1) * 30 : page * 30],
                len(self.local),
            )
        )

    def render(self, result):
        uid, _, _, profile, rows, total = result
        if self.uid != uid:
            self.tabs.button(2).setText("喜欢")
        super().render(result)
        self.bio.setText(profile["name"])
        self.copy.setText(f"@{uid}")
        self.copy.setToolTip(f"复制 UID {uid}")
        self.sync_watch()
        if not self.tab:
            self.show_follow(profile.get("following"))
            n = profile.get("archives") if profile.get("warning") else total
            self.tabs.button(0).setText(f"作品 {compact(n)}")
            for (widget, _), value in zip(
                self.numbers,
                [
                    n,
                    profile.get("fans"),
                    profile.get("following_count"),
                    profile.get("likes"),
                ],
                strict=True,
            ):
                widget.setProperty("amount", compact(value))
            self.format_stats()
            if profile.get("warning"):
                self.message.setText(explain(profile["warning"]))
        else:
            if self.tab == 2:
                self.tabs.button(2).setText(f"喜欢 {total}")
            self.message.setText(
                f"共 {total} 个视频"
                if total
                else ("暂无公开合集或系列" if self.tab == 1 else "暂无可查看的喜欢视频")
            )
        for row, video in enumerate(rows):
            key = video["bvid"]
            self.grid.cell(row, 7, compact(video.get("play")))
            self.grid.actions(
                row, 8, [("下载", lambda k=key: self.enqueue_rows({k: self.videos[k]}))]
            )
        self.lock(False)

    def enqueue_rows(self, videos):
        if videos and self.window().downloads.enqueue(self, videos):
            self.window().navigate(5)

    def download_all(self):
        if self.tab:
            self.enqueue_rows({v["bvid"]: v for _, rows in self.groups for v in rows})
        elif self.pages == 1:
            self.enqueue_rows({key: self.videos[key] for key in self.items})
        else:
            self.run_job(self.uid, 1, self.sort, action="all")

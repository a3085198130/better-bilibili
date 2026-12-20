from pathlib import Path

from PySide6.QtCore import QSize, QUrl, Slot
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from ...core.personal import cookie_value
from ..controls import Stepper
from .common import Covers, Empty
from .table import STATES, Table


class Downloads(QWidget):
    def __init__(self, manager, pictures):
        super().__init__()
        self.manager = manager
        self.live = {}
        layout = QVBoxLayout(self)

        self.covers = Covers(self, pictures)
        self.covers.ready.connect(self.paint_cover)
        self.targets = {}
        row = QHBoxLayout()
        layout.addLayout(row)
        self.filters = QComboBox()
        self.filters.addItems(["全部", "下载中", "已完成", "失败"])
        row.addWidget(self.filters)
        self.count = QLabel(objectName="muted")
        row.addWidget(self.count, 1)
        self.empty = Empty("暂无下载记录")
        layout.addWidget(self.empty, 1)
        self.tasks = Table(
            {"标题": 0, "清晰度": 84, "进度": 130, "速度": 106, "状态": 82, "操作": 206}
        )
        self.tasks.setIconSize(QSize(76, 46))
        layout.addWidget(self.tasks, 1)
        self.tasks.verticalScrollBar().valueChanged.connect(self.load_visible)
        self.filters.currentIndexChanged.connect(self.refresh)
        manager.changed.connect(self.refresh)
        manager.progress.connect(self.progress)
        self.refresh()

    def enqueue(self, page, videos=None):
        selected = (
            videos
            if videos is not None
            else {key: page.videos[key] for key in page.selected}
        )
        if not selected:
            return False
        dialog = QDialog(self)
        dialog.setWindowTitle(f"下载 {len(selected)} 个视频")
        form = QFormLayout(dialog)
        quality = QComboBox()
        quality.addItems(["4K", "1080p", "720p", "仅音频"])
        quality.setCurrentText(page.quality.currentText())
        part = Stepper(minimum=1, maximum=9999)
        cookie = QLineEdit()
        cookie.setEchoMode(QLineEdit.Password)
        cover = QCheckBox("保存封面")
        cfg = self.manager.cfg.data
        cover.setChecked(cfg["cover"])
        subtitles = QCheckBox("保存可用字幕")
        subtitles.setChecked(cfg["subtitles"])
        danmaku = QCheckBox("保存弹幕")
        danmaku.setChecked(cfg["danmaku"])
        form.addRow("最高画质", quality)
        form.addRow("每个视频下载第几 P", part)
        form.addRow("Cookie（可选，仅本次）", cookie)
        saved = QCheckBox("使用已登录账号")
        saved.setChecked(bool(page.kind or getattr(self.window(), "account", None)))
        form.addRow(saved)
        form.addRow(cover, subtitles)
        form.addRow(danmaku)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        accepted = dialog.exec()
        dialog.deleteLater()
        if not accepted:
            return False
        try:
            secret = cookie.text() or (cookie_value() if saved.isChecked() else "")
            if saved.isChecked() and not secret:
                raise ValueError("请先保存 Cookie")
        except ValueError as exc:
            QMessageBox.warning(self, "无法下载", str(exc))
            return False
        with self.manager.db as db:
            if not db.in_transaction:
                db.execute("BEGIN")
            for key in selected:
                self.manager.add(
                    selected[key].get("creator", page.creator),
                    selected[key],
                    quality=quality.currentText(),
                    part=part.value(),
                    defer=True,
                    cookie=secret,
                    cover=cover.isChecked(),
                    subtitles=subtitles.isChecked(),
                    danmaku=danmaku.isChecked(),
                )
        self.manager.pump()
        if videos is None:
            page.select(False)
        return True

    def control(self, key, action):
        try:
            secret = ""
            if action == "retry" and getattr(self.window(), "account", None):
                secret = cookie_value()
            self.manager.control(key, action, secret)
        except ValueError:
            cookie, ok = QInputDialog.getText(
                self, "恢复下载", "重新输入 Cookie", QLineEdit.Password
            )
            if ok and cookie:
                self.manager.control(key, action, cookie)

    def open_folder(self, path):
        folder = Path(path).parent
        if not folder.is_dir() or not QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(folder))
        ):
            QMessageBox.warning(self, "打开失败", "文件夹不存在或无法打开")

    def showEvent(self, event):
        super().showEvent(event)
        self.load_visible()

    def load_visible(self):
        if not self.isVisible() or self.manager.closing:
            return
        start = max(0, self.tasks.rowAt(0))
        count = self.tasks.viewport().height() // 64 + 3
        for url in self.urls[start : start + count]:
            self.covers.get(url)

    def paint_cover(self, url, pix):
        for item in self.targets.get(url, []):
            item.setIcon(QIcon(pix))

    def refresh(self):
        self.urls = []
        self.targets.clear()
        state = ["", "downloading", "completed", "failed"][self.filters.currentIndex()]
        rows = self.manager.db.execute(
            "SELECT d.id,v.title,d.quality,d.status,d.error,d.path,json_extract(d.options,'$.part'),v.cover,c.name FROM DownloadTask d LEFT JOIN Video v USING(bvid) LEFT JOIN Creator c USING(uid) WHERE (?='' OR d.status=?) ORDER BY d.id DESC",
            (state, state),
        ).fetchall()
        self.count.setText(f"共 {len(rows)} 个任务")
        self.empty.setVisible(not rows)
        self.empty.label.setText("没有符合筛选条件的任务" if state else "暂无下载记录")
        self.tasks.setVisible(bool(rows))
        self.tasks.clearContents()
        self.tasks.setRowCount(len(rows))
        self.items = {}
        for row, (
            key,
            title,
            quality,
            status,
            error,
            path,
            part,
            url,
            author,
        ) in enumerate(rows):
            item = self.tasks.cell(
                row,
                0,
                f"{title or '视频'}  ·  P{part or 1}\n{author or '—'}",
            )
            self.urls.append(url)
            if url:
                self.targets.setdefault(url, []).append(item)
            self.tasks.cell(row, 1, quality)
            bar = QProgressBar()
            bar.setValue(100 if status == "completed" else 0)
            self.tasks.setCellWidget(row, 2, bar)
            speed = self.tasks.cell(row, 3, "—")
            self.items[key] = bar, speed
            if key in self.live and key in self.manager.active:
                self.progress(key, *self.live[key])
            else:
                self.live.pop(key, None)
            label = (
                "正在停止"
                if key in self.manager.requests
                else STATES.get(status, status)
            )
            self.tasks.cell(row, 4, label).setToolTip(error or path or label)
            actions = []
            if status == "completed" and path:
                actions.append(("打开文件夹", lambda p=path: self.open_folder(p)))
            if status in ("waiting", "downloading"):
                actions.append(("暂停", lambda k=key: self.control(k, "pause")))
            if status == "paused":
                actions.append(("继续", lambda k=key: self.control(k, "resume")))
            if status in ("failed", "cancelled"):
                actions.append(("重试", lambda k=key: self.control(k, "retry")))
            if status in ("waiting", "downloading", "paused"):
                actions.append(("取消", lambda k=key: self.control(k, "cancel")))
            actions.append(("删除", lambda k=key: self.control(k, "delete")))
            self.tasks.actions(row, 5, actions)
        self.load_visible()

    @Slot(int, float, float, int)
    def progress(self, key, percent, speed, eta):
        if key not in self.manager.active:
            return
        self.live[key] = percent, speed, eta
        if key not in self.items:
            return
        bar, cell = self.items[key]
        bar.setValue(int(percent))
        bar.setToolTip(f"剩余 {eta} 秒" if eta >= 0 else "正在估算")
        cell.setText(
            f"{speed / 1048576:.2f} MiB/s" + (f"\n剩余 {eta} 秒" if eta >= 0 else "")
        )

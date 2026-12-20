from datetime import datetime

from PySide6.QtCore import QSize, Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...core.bilibili_api import image_bytes
from ...utils.bilibili import parse_uid
from ...workers.base import Worker
from ..controls import Stepper
from ..sidebar import icon, paths
from ..surfaces import shadow
from .table import Table, quality_box


class MonitorPage(QWidget):
    openSpace = Signal(str)

    def __init__(self, monitor):
        super().__init__()
        self.monitor = monitor
        self.images = QThreadPool(self)
        self.images.setMaxThreadCount(3)
        self.cache = {}
        self.pending = {}
        self.icons = {}
        cfg = monitor.downloads.cfg.data
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(18)
        header = QHBoxLayout()
        badge = QLabel(objectName="pulse")
        badge.setPixmap(icon(paths[10], "#00BB8E").pixmap(24, 24))
        header.addWidget(badge)
        header.addWidget(QLabel("监控中心", objectName="title"))
        self.state = QLabel(objectName="ready")
        header.addWidget(self.state)
        header.addStretch()
        self.toggle = QPushButton()
        self.toggle.clicked.connect(lambda: monitor.set_paused(not monitor.paused))
        header.addWidget(self.toggle)
        box.addLayout(header)
        card = QFrame(objectName="card")
        shadow(card)
        box.addWidget(card)
        panel = QVBoxLayout(card)
        panel.setContentsMargins(14, 12, 14, 12)
        panel.setSpacing(12)
        bar = QHBoxLayout()
        self.field = QLineEdit(placeholderText="输入 UID 或空间链接")
        self.field.setClearButtonEnabled(True)
        self.interval = Stepper(minimum=5, maximum=60, value=cfg["monitor_interval"])
        self.interval.setSuffix(" 分钟")
        self.quality = quality_box(cfg["default_quality"])
        self.auto = QCheckBox("自动下载")
        self.auto.setChecked(True)
        add = QPushButton("添加监控", objectName="primary")
        add.clicked.connect(self.add)
        self.field.returnPressed.connect(self.add)
        for widget in (self.field, self.interval, self.quality, self.auto, add):
            bar.addWidget(widget)
        panel.addLayout(bar)
        self.history = QCheckBox("首次补下最新 1 个视频")
        panel.addWidget(self.history)
        self.summary = QLabel(objectName="muted")
        box.addWidget(self.summary)
        self.list = Table(
            {
                "UP 主": 0,
                "间隔 / 画质": 108,
                "上次检测": 100,
                "最新状态": 115,
                "启用": 52,
                "操作": 305,
            },
            76,
        )

        self.list.setIconSize(QSize(38, 38))
        box.addWidget(self.list, 1)
        monitor.changed.connect(self.refresh)
        self.refresh()

    def add(self):
        try:
            value = self.field.text().strip()
            if "b23.tv/" in value:
                raise ValueError("请使用完整空间链接或 UID")
            uid = parse_uid(value)
            if self.monitor.db.execute(
                "SELECT 1 FROM MonitorRule WHERE uid=?", (uid,)
            ).fetchone():
                raise ValueError("规则已存在，请点击编辑")
            self.monitor.save(
                uid,
                self.interval.value(),
                self.quality.currentText(),
                self.auto.isChecked(),
                True,
                self.history.isChecked(),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "无法添加", str(exc))
        else:
            self.field.clear()
            self.history.setChecked(False)

    def remove(self, uid):
        if (
            QMessageBox.question(self, "删除规则", f"停止监控 UID {uid} 并删除规则？")
            == QMessageBox.Yes
        ):
            self.monitor.remove(uid)

    def edit(self, uid):
        m = self.monitor
        cfg = m.downloads.cfg.data
        values = m.db.execute(
            "SELECT interval_minutes,quality,auto_download,enabled,download_latest,last_seen_bvid FROM MonitorRule WHERE uid=?",
            (uid,),
        ).fetchone() or (
            cfg["monitor_interval"],
            cfg["default_quality"],
            False,
            True,
            False,
            None,
        )
        dialog = QDialog(self)
        dialog.setWindowTitle("编辑监控" if uid else "添加监控")
        form = QFormLayout(dialog)
        field = QLineEdit(str(uid) if uid else "")
        field.setReadOnly(bool(uid))
        form.addRow("UP 主 UID", field)
        interval = Stepper(minimum=5, maximum=60, value=values[0])
        form.addRow("间隔（分钟）", interval)
        quality = QComboBox()
        quality.addItems(["4K", "1080p", "720p", "仅音频"])
        quality.setCurrentText(values[1])
        form.addRow("画质", quality)
        auto = QCheckBox("自动下载")
        enabled = QCheckBox("启用规则")
        history = QCheckBox("首次补下最新 1 个视频")
        history.setEnabled(values[5] is None)
        for check, value in zip((auto, enabled, history), values[2:5], strict=True):
            check.setChecked(bool(value))
            form.addRow(check)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        while dialog.exec():
            try:
                key = int(field.text())
                if (
                    not uid
                    and m.db.execute(
                        "SELECT 1 FROM MonitorRule WHERE uid=?", (key,)
                    ).fetchone()
                ):
                    QMessageBox.warning(self, "规则已存在", "请选中已有规则编辑")
                    continue
                m.save(
                    key,
                    interval.value(),
                    quality.currentText(),
                    auto.isChecked(),
                    enabled.isChecked(),
                    history.isChecked(),
                )
            except (ValueError, OverflowError):
                QMessageBox.warning(self, "无法保存", "请输入正确的数字 UID")
            else:
                break
        dialog.deleteLater()

    def refresh(self):
        m = self.monitor
        rows = m.db.execute("""SELECT uid,name,avatar,interval_minutes,quality,auto_download,enabled,last_seen_bvid,last_check_time,error
            FROM MonitorRule ORDER BY uid""").fetchall()
        enabled = sum(row[6] for row in rows)
        errors = sum(bool(row[9]) for row in rows if row[6])
        self.state.setText("已暂停" if m.paused else "运行中" if enabled else "就绪")
        self.toggle.setText("恢复全部监控" if m.paused else "暂停全部监控")
        self.summary.setText(
            f"监控列表    {enabled} / {len(rows)} 位已启用      ·      {errors} 位检测异常"
        )
        self.icons = {}
        scrollbar = self.list.verticalScrollBar()
        position = scrollbar.value()
        self.list.clearContents()
        self.list.setRowCount(len(rows))
        for row, (
            uid,
            name,
            url,
            interval,
            quality,
            auto,
            on,
            bv,
            checked,
            error,
        ) in enumerate(rows):
            item = self.list.cell(row, 0, f"{name}\nUID {uid}")
            item.setIcon(self.cache.get(url, icon(paths[2], "#FF6581")))
            if url:
                self.icons.setdefault(url, []).append(item)
                if url not in self.cache and url not in self.pending.values():
                    job = Worker(image_bytes, url)
                    self.pending[job.result] = url
                    job.result.done.connect(self.avatar)
                    job.result.failed.connect(self.avatar_error)
                    self.images.start(job)
            self.list.cell(
                row,
                1,
                f"{interval} 分钟\n{quality}" if auto else f"{interval} 分钟\n仅通知",
            )
            self.list.cell(
                row,
                2,
                datetime.fromtimestamp(checked).strftime("%m-%d\n%H:%M:%S")
                if checked
                else "尚未检测",
            )
            state = (
                "检测中…"
                if m.busy(uid)
                else "已停用"
                if not on
                else "已暂停"
                if m.paused
                else "检测失败"
                if error
                else "等待基线"
                if bv is None
                else "运行中"
            )
            status = self.list.cell(row, 3, state + ("\n" + bv if bv else ""))
            status.setToolTip(error or bv or state)
            switch = QCheckBox()
            switch.setChecked(bool(on))
            switch.setAccessibleName(f"启用 {name} 的监控")
            switch.clicked.connect(lambda flag, key=uid: m.set_enabled(key, flag))
            self.list.setCellWidget(row, 4, switch)
            self.list.actions(
                row,
                5,
                [
                    ("立即检测", lambda key=uid: m.check(key)),
                    ("打开主页", lambda key=uid: self.openSpace.emit(str(key))),
                    ("编辑", lambda key=uid: self.edit(key)),
                    ("取消监控", lambda key=uid: self.remove(key)),
                ],
            )

        scrollbar.setValue(position)

    @Slot(object)
    def avatar(self, content):
        url = self.pending.pop(self.sender())
        pix = QPixmap()
        if pix.loadFromData(content):
            self.cache[url] = QIcon(
                pix.scaled(76, 76, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
            for item in self.icons.get(url, []):
                item.setIcon(self.cache[url])
        else:
            self.cache[url] = icon(paths[2], "#FF6581")

    @Slot(str)
    def avatar_error(self, _message):
        url = self.pending.pop(self.sender())
        self.cache[url] = icon(paths[2], "#FF6581")

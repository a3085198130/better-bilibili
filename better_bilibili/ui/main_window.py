from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QThreadPool, QTimer, QUrl, Slot
from PySide6.QtGui import (
    QDesktopServices,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ..core.auth_service import AuthService
from ..core.bilibili_api import image_bytes
from ..core.downloader import DownloadManager
from ..core.monitor_manager import MonitorManager
from ..core.personal import save_cookie
from ..utils.ffmpeg_utils import find_ffmpeg
from ..utils.resources import resource
from ..workers.base import Worker
from .account_popup import AccountPopup
from .controls import Stepper, Switch
from .floating_bar import FloatingBar
from .login_dialog import LoginDialog
from .pages.common import Empty, Request
from .pages.community import Friends, Live
from .pages.downloads import Downloads
from .pages.home import Feed
from .pages.home_page import HomePage
from .pages.monitor import Notifications
from .pages.monitor_page import MonitorPage
from .pages.uploader import Uploader
from .pages.user_space_page import UserSpacePage
from .sidebar import Sidebar, icon, names, paths
from .surfaces import shadow
from .tray import Tray


class MainWindow(QMainWindow):
    def __init__(self, cfg, db):
        super().__init__()
        self.setWindowTitle("Better-Bilibili · 本地媒体工作台")
        from PySide6.QtCore import QDir

        QDir.setSearchPaths("bbicons", [str(resource("main.qss").parent)])
        screen = self.screen().availableGeometry()
        self.resize(min(1200, screen.width() - 32), min(800, screen.height() - 56))
        self.setMinimumSize(1000, 680)
        self.state = QSettings(str(cfg.root / "window.ini"), QSettings.IniFormat)
        self.db = db
        self.cfg = cfg
        self.video_pages = []
        self.account = None
        self.gates = []
        self.network = QThreadPool(self)
        self.network.setMaxThreadCount(4)
        self.pictures = QThreadPool(self)
        self.pictures.setMaxThreadCount(5)
        self.manager = DownloadManager(cfg, db)
        self.exiting = False
        self.monitor = MonitorManager(self.manager)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setStyleSheet(resource("main.qss").read_text(encoding="utf8"))
        self.sidebar = Sidebar()
        layout.addWidget(self.sidebar)
        self.stack = QStackedWidget()

        for i, name in enumerate(names):
            if i == 0:
                self.home = HomePage(self.quick, self.db)
                self.stack.addWidget(self.home)
                continue
            page = QWidget()
            box = QVBoxLayout(page)
            box.setContentsMargins(28, 28, 28, 28)
            box.setSpacing(18)
            if i not in (2, 10, 11):
                box.addWidget(QLabel(name, objectName="title"))
            if i == 1:
                self.search = Feed(self)
                self.search_input = self.search.query
                box.addWidget(self.search)
            elif i == 3:
                self.live = Live(self)
                box.addWidget(self.live)
            elif i == 4:
                self.popular = Feed(self, True)
                box.addWidget(self.popular)
            elif i == 9:
                self.friends = Friends(self)
                box.addWidget(self.friends)
            elif i == 2:
                self.uploader = UserSpacePage(self.manager, self.monitor)
                self.video_pages.append(self.uploader)
                box.addWidget(self.uploader)
            elif i == 5:
                self.downloads = Downloads(self.manager, self.pictures)
                box.addWidget(self.downloads)
                self.uploader.download.clicked.connect(
                    lambda: self.enqueue(self.uploader)
                )
            elif i in (6, 7):
                library = Uploader(self.manager, "likes" if i == 6 else "favorites")
                self.video_pages.append(library)
                library.download.clicked.connect(lambda _, p=library: self.enqueue(p))
                gate = QStackedWidget()
                gate.addWidget(
                    Empty(
                        "请先登录 B站账号",
                        "登录账号",
                        lambda: self.login_dialog.begin(),
                    )
                )
                gate.addWidget(library)
                self.gates.append(gate)
                box.addWidget(gate)
            elif i == 8:
                self.notifications = Notifications(self.monitor, self.open_space)
                box.addWidget(self.notifications)
            elif i == 10:
                self.monitor_page = MonitorPage(self.monitor)
                self.monitor_page.openSpace.connect(self.open_space)
                box.addWidget(self.monitor_page)
            elif i == 11:
                box.addWidget(settings(self))
            self.stack.addWidget(page)
        self.tray = Tray(self, self.monitor)
        self.auth_pool = QThreadPool(self)
        self.auth_pool.setMaxThreadCount(1)
        self.checking = None
        self.auth = AuthService()
        self.account = None
        self.login_dialog = LoginDialog(self, self.auth, self.auth_pool)
        self.login_dialog.loggedIn.connect(self.login_success)
        self.popup = AccountPopup(self)
        self.sidebar.account.clicked.connect(self.open_account)
        self.popup.settingsRequested.connect(self.focus_account)
        self.popup.logoutRequested.connect(self.logout)
        for page in self.video_pages[1:]:
            page.authenticated.connect(self.signed_in)
            page.expired.connect(self.expired)
        self.activity = QStatusBar()
        self.activity.setSizeGripEnabled(False)
        # Keep the account button flush with the bottom edge of the sidebar.
        right = QWidget()
        column = QVBoxLayout(right)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.stack, 1)
        column.addWidget(self.activity)
        layout.addWidget(right, 1)
        self.activity.setFixedHeight(66)
        self.floating = FloatingBar(self)
        self.manager.progress.connect(self.show_progress)
        self.login_link = QPushButton("登录 / 重新登录", objectName="sessionStatus")
        self.login_link.setCursor(Qt.PointingHandCursor)
        self.login_link.clicked.connect(self.open_session)
        self.activity.addPermanentWidget(self.login_link)
        gap = QWidget()
        gap.setFixedWidth(236)
        self.activity.addPermanentWidget(gap)
        self.paste_space = QShortcut(QKeySequence("Ctrl+V"), self)
        self.paste_space.setContext(Qt.WindowShortcut)
        self.paste_space.activated.connect(
            lambda: self.open_space(QApplication.clipboard().text().strip())
        )
        self.shortcuts = []
        for sequence, index in [("Ctrl+K", 1), ("Ctrl+L", 2), ("Ctrl+4", 4)]:
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(lambda i=index: self.quick(i))
            self.shortcuts.append(shortcut)
        self.manager.changed.connect(self.update_monitor)
        self.monitor.changed.connect(self.update_monitor)
        self.update_monitor()
        self.sidebar.group.idClicked.connect(self.navigate)
        self.sidebar.brand.clicked.connect(lambda: self.navigate(0))
        self.sidebar.collapse(self.state.value("small", False, type=bool))
        if self.state.value("compactLayout", False, type=bool) and self.state.contains(
            "geometry"
        ):
            self.restoreGeometry(self.state.value("geometry"))
        self.navigate(self.state.value("page", 0, type=int))
        rows = db.execute(
            "SELECT id,path FROM DownloadTask WHERE status='completed' AND size_bytes IS NULL AND path IS NOT NULL"
        ).fetchall()
        if rows:
            worker = Worker(legacy_files, rows)
            worker.result.done.connect(self.backfill)
            self.auth_pool.start(worker)

    @Slot(object)
    def backfill(self, rows):
        if self.manager.closing:
            return
        with self.db as db:
            db.executemany(
                "UPDATE DownloadTask SET size_bytes=?, completed_at=coalesce(completed_at,?) WHERE id=? AND path=? AND size_bytes IS NULL",
                rows,
            )
        self.home.refresh()

    def open_space(self, value):
        if not value:
            return
        self.navigate(2)
        self.uploader.input.setText(str(value))
        self.uploader.input.setFocus()
        self.uploader.start()

    def quick(self, index):
        if index == 7 and not self.sidebar.name:
            QMessageBox.information(self, "收藏视频", "请先登录，再查看收藏视频。")
            self.focus_account()
            return
        self.navigate(index)
        if index in (1, 2):
            field = self.search_input if index == 1 else self.uploader.input
            field.setFocus(Qt.ShortcutFocusReason)
            field.selectAll()

    def navigate(self, i):
        if not 0 <= i < len(names):
            i = 0
        if i == 0:
            self.home.refresh()
        self.paste_space.setEnabled(i == 0)
        self.stack.setCurrentIndex(i)
        self.sidebar.select(i)
        QTimer.singleShot(0, self.load_current)

    def load_current(self):
        if self.manager.closing:
            return
        index = self.stack.currentIndex()
        if index == 4 and not self.popular.criteria:
            self.popular.start()
        if index in (6, 7) and self.sidebar.name:
            library = self.video_pages[index - 5]
            if not library.uid and not library.pending:
                library.start()
        if (
            index == 9
            and self.friends.types.currentIndex()
            and self.account
            and not self.friends.following
            and not self.friends.request.pending
        ):
            self.friends.start()

    def enqueue(self, page):
        if self.downloads.enqueue(page):
            self.navigate(5)

    @Slot(int, float, float, int)
    def show_progress(self, key, percent, speed, eta):
        if key not in self.manager.active:
            return
        remaining = f"{eta} 秒" if eta >= 0 else "估算中"
        detail = (
            f"#{key} · {percent:.0f}% · {speed / 1048576:.2f} MiB/s · 剩余 {remaining}"
        )
        self.floating.progress.setText(f"{percent:.0f}%")
        self.floating.progress.setToolTip(detail)
        self.home.badge.setToolTip(detail)
        self.activity.showMessage(detail)

    def update_monitor(self):
        count, errors = self.db.execute(
            "SELECT count(*),sum(error<>'') FROM MonitorRule WHERE enabled=1"
        ).fetchone()
        text = f"监控运行中 · {count} 个UP主" if count else "工作台已就绪"
        if self.live.saved:
            text = f"监控运行中 · {count} 个UP主 · {len(self.live.saved)} 个直播间"
        if errors:
            text = f"监控异常 · {errors} 个"
        if self.monitor.paused:
            text = "监控已暂停"
        if self.manager.active:
            text = f"正在下载 {len(self.manager.active)} 个任务"
        self.activity.showMessage(text)
        if not self.manager.active:
            self.floating.progress.setText("进度")
            self.floating.progress.setToolTip("查看下载任务")
            self.home.badge.setToolTip(self.account_hint.text())
        self.floating.sync(text)
        state = (
            "下载中"
            if self.manager.active
            else "监控中"
            if (count or self.live.saved) and not self.monitor.paused
            else "就绪"
        )
        self.home.badge.setText("●  " + state)
        self.home.refresh()
        unread = self.db.execute(
            "SELECT count(*) FROM Notification WHERE is_read=0"
        ).fetchone()[0]
        self.sidebar.group.button(10).setToolTip(
            f"已启用 {count} 位 · 异常 {errors or 0} 位"
        )
        color = "#999BA7" if self.monitor.paused else "#F59E0B" if errors else "#13BD8C"
        self.sidebar.monitor_dot.setStyleSheet(f"background:{color};border-radius:4px;")
        self.sidebar.monitor_dot.setVisible(bool(count or self.live.saved))
        self.sidebar.unread.setVisible(unread > 0)
        self.sidebar.group.button(8).setToolTip(f"通知 · {unread} 条未读")

    def open_general(self):
        self.navigate(11)
        self.categories.button(2).click()

    def focus_account(self):
        self.navigate(11)
        self.categories.button(0).click()
        self.settings_scroll.ensureWidgetVisible(self.cookie_field)
        self.cookie_field.setFocus(Qt.OtherFocusReason)

    def open_session(self):
        if self.sidebar.name:
            self.focus_account()
        else:
            self.login_dialog.begin()

    def open_account(self):
        if self.sidebar.name:
            self.popup.open_above(self.sidebar.account, self.sidebar.name)
        else:
            self.login_dialog.begin()

    @Slot(object)
    def login_success(self, account):
        self.clear_session()
        self.settings_status.clear()
        self.apply_account(account)

    def apply_account(self, account):
        self.account = account
        self.signed_in(account.name if account else "")
        if account and account.face:
            worker = Worker(lambda: (account, image_bytes(account.face)))
            worker.result.done.connect(self.set_face)
            self.auth_pool.start(worker)

    @Slot(object)
    def set_face(self, result):
        account, content = result
        pix = QPixmap()
        if account is not self.account or not pix.loadFromData(content):
            return
        avatar = QPixmap(40, 40)
        avatar.fill(Qt.transparent)
        painter = QPainter(avatar)
        painter.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addEllipse(0, 0, 40, 40)
        painter.setClipPath(path)
        painter.drawPixmap(
            0,
            0,
            pix.scaled(40, 40, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation),
        )
        painter.end()
        self.settings_face.setPixmap(avatar)
        self.settings_face.show()

    def verify_account(self):
        worker = Worker(self.auth.restore)
        self.checking = worker.result
        worker.result.done.connect(self.verified)
        worker.result.failed.connect(self.verification_failed)
        self.auth_pool.start(worker)

    @Slot(object)
    def verified(self, account):
        if self.checking is not None and self.sender() is self.checking:
            self.apply_account(account)

    @Slot(str)
    def verification_failed(self, message):
        if self.checking is not None and self.sender() is self.checking:
            self.checking = None
            self.apply_account(None)
            self.account_hint.setText(message[:120])
            self.logout_button.setText("清除凭据")
            self.logout_button.show()

    @Slot(str)
    def signed_in(self, name):
        self.checking = None
        if not name or (self.account and self.account.name != name):
            self.account = None
        if not self.account:
            self.settings_face.hide()
        changed = self.sidebar.name != name
        self.sidebar.set_account(name)
        self.login_link.setText("●  已登录" if name else "登录 / 重新登录")
        self.login_link.setToolTip(f"{name} · 账号与设置" if name else "登录 B站账号")
        self.login_link.setProperty("online", bool(name))
        self.login_link.style().unpolish(self.login_link)
        self.login_link.style().polish(self.login_link)
        self.login_link.updateGeometry()
        self.login_link.update()
        self.login_button.setText("切换账号" if name else "扫码或使用 Cookie 登录")
        for gate in self.gates:
            gate.setCurrentIndex(int(bool(name)))
        if changed:
            self.friends.reset()
            QTimer.singleShot(0, self.load_current)
        if changed:
            self.uploader.account_changed()
        info = f"已登录 · {name}" if name else "未登录 · 请选择登录方式"
        if self.account:
            info += f"\nUID {self.account.uid}   ·   {'大会员' if self.account.vip else '普通会员'}"
        self.account_hint.setText(info)
        self.logout_button.setText("退出账号")
        self.logout_button.setVisible(bool(name))
        self.home.badge.setToolTip(info)
        self.update_monitor()

    def clear_session(self):
        self.checking = None
        for player in list(getattr(self, "players", ())):
            if player.isVisible():
                player.reject()
        self.auth_pool.clear()
        self.popup.hide()
        self.cookie_field.clear()
        self.signed_in("")
        for page in self.video_pages[1:]:
            page.reset_account()

    def expired(self):
        self.clear_session()
        self.account_hint.setText("Cookie 已失效，请重新登录")
        self.logout_button.setText("清除凭据")
        self.logout_button.show()

    def logout(self):
        if (
            QMessageBox.question(
                self,
                "退出当前账号",
                "确认清除本机保存的 Cookie 并停止读取收藏和点赞列表？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        try:
            save_cookie("")
        except ValueError as exc:
            QMessageBox.warning(self, "退出失败", str(exc))
            return
        self.clear_session()
        self.settings_status.clear()

    def exit_app(self):
        self.exiting = True
        self.close()

    def closeEvent(self, event):
        if (
            not self.exiting
            and self.cfg.data.get("close_to_tray", True)
            and self.tray.isVisible()
            and self.tray.isSystemTrayAvailable()
        ):
            event.ignore()
            self.hide()
            return
        self.checking = None
        for player in list(getattr(self, "players", ())):
            if player.isVisible():
                player.reject()
        self.auth_pool.clear()
        if self.login_dialog.isVisible():
            self.login_dialog.reject()
        self.home.timer.stop()
        for parser in self.uploader.parsers:
            parser.requestInterruption()
        self.live.timer.stop()
        self.live.poll.pending = self.live.query.pending = None
        self.network.clear()
        self.pictures.clear()
        self.monitor.shutdown()
        self.monitor_page.images.clear()
        self.manager.shutdown()
        for page in self.video_pages:
            page.cancel.set()
            page.images.clear()
        if (
            getattr(self, "players", None)
            or self.network.activeThreadCount()
            or self.pictures.activeThreadCount()
            or self.auth_pool.activeThreadCount()
            or self.monitor.pool.activeThreadCount()
            or self.monitor_page.images.activeThreadCount()
            or self.manager.active
            or self.uploader.parsers
            or any(page.images.activeThreadCount() for page in self.video_pages)
        ):
            self.setEnabled(False)
            self.setWindowTitle("正在等待后台任务停止…")
            event.ignore()
            QTimer.singleShot(150, self.close)
            return
        self.state.setValue("page", self.stack.currentIndex())
        self.state.setValue("compactLayout", True)
        self.state.setValue("geometry", self.saveGeometry())
        self.state.setValue("small", self.sidebar.small)
        self.state.sync()
        self.uploader.images.clear()
        self.floating.shutdown()
        self.tray.hide()
        super().closeEvent(event)
        if self.exiting:
            QApplication.quit()


def settings(window):
    manager = window.manager
    cfg = manager.cfg
    d = cfg.data
    shell = QWidget()
    layout = QHBoxLayout(shell)
    layout.setContentsMargins(10, 24, 10, 0)
    layout.setSpacing(10)
    nav = QFrame(objectName="card")
    shadow(nav)
    nav.setFixedWidth(190)
    left = QVBoxLayout(nav)
    left.addWidget(QLabel("设置", objectName="sectionTitle"))
    left.addWidget(QLabel("管理工作台偏好", objectName="muted"))
    left.addSpacing(12)
    layout.addStretch(1)
    layout.addWidget(nav, 0, Qt.AlignTop)
    pages = QStackedWidget()
    pages.setMaximumWidth(630)
    layout.addWidget(pages, 14)
    layout.addStretch(1)
    window.categories = QButtonGroup(shell)
    panels = []
    for i, (title, index) in enumerate(
        [
            ("账号管理", 2),
            ("下载配置", 5),
            ("通用设置", 11),
            ("快捷键", 4),
            ("高级设置", 11),
        ]
    ):
        button = QPushButton("  " + title, objectName="category")
        button.setIcon(icon(paths[index], "#888891"))
        button.setCheckable(True)
        window.categories.addButton(button, i)
        left.addWidget(button)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        w.setObjectName("settingsBody")
        panel = QVBoxLayout(w)
        panel.setAlignment(Qt.AlignTop)
        panel.setSpacing(18)
        panel.setContentsMargins(10, 0, 10, 20)
        panels.append(panel)
        scroll.setWidget(w)
        pages.addWidget(scroll)
    window.categories.idClicked.connect(pages.setCurrentIndex)
    window.categories.button(0).click()
    window.settings_scroll = pages.widget(0)

    def section(index, title):
        card = QFrame(objectName="card")
        shadow(card, 18, 16)
        panels[index].addWidget(card)
        form = QFormLayout(card)
        form.setContentsMargins(16, 16, 16, 16)
        form.setVerticalSpacing(14)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.addRow(QLabel(title, objectName="panelHeading"))
        return form

    form = section(0, "当前账号")
    window.account_hint = QLabel("未登录 · 请在下方添加 Cookie", objectName="muted")
    window.account_hint.setTextFormat(Qt.PlainText)
    window.account_hint.setWordWrap(True)
    window.account_hint.setObjectName("currentAccount")
    window.cookie_field = cookie = QLineEdit()
    cookie.setEchoMode(QLineEdit.Password)
    cookie.setPlaceholderText("粘贴本人 B 站 Cookie，凭据将保存到系统凭据库")
    window.logout_button = clear = QPushButton("退出账号")
    clear.hide()
    row = QHBoxLayout()
    window.settings_face = QLabel()
    window.settings_face.hide()
    row.addWidget(window.settings_face)
    row.addWidget(window.account_hint, 1)
    row.addWidget(clear)
    form.addRow(row)
    form = section(0, "登录账号")
    window.login_button = browser = QPushButton(
        "扫码或使用 Cookie 登录", objectName="primary"
    )
    browser.clicked.connect(lambda: window.login_dialog.begin())
    form.addRow(browser)
    form = section(0, "手动录入 Cookie")
    cookie.setMinimumHeight(64)
    form.addRow(cookie)
    confirm = QPushButton("验证并登录", objectName="primary")
    right = QHBoxLayout()
    right.addStretch()
    right.addWidget(confirm)
    form.addRow(right)
    form = section(1, "保存位置")
    folder = QLineEdit(d["download_dir"])
    folder.setObjectName("downloadDirectory")
    folder_status = QLabel(objectName="muted")
    folder_status.setTextFormat(Qt.PlainText)
    folder_status.setWordWrap(True)
    folder.textChanged.connect(folder_status.clear)

    def directory():
        value = folder.text().strip()
        if not value:
            raise ValueError("请填写下载目录")
        path = Path(value)
        if not path.is_absolute():
            raise ValueError("请填写完整的下载路径，或点击「选择…」")
        return str(path)

    def save_directory():
        try:
            cfg.save(download_dir=directory())
        except (OSError, ValueError) as exc:
            folder_status.setText(f"保存失败 · {exc}")
            return
        folder.setText(cfg.data["download_dir"])
        folder_status.setText("下载目录已保存，新任务将使用此路径。")

    folder.returnPressed.connect(save_directory)
    ff = QLineEdit(d["ffmpeg_path"])
    ff.setPlaceholderText("留空自动检测 PATH")
    advanced = section(4, "FFmpeg 与日志")
    result = QLabel(objectName="muted")
    result.setWordWrap(True)
    detect = QPushButton("检测 FFmpeg")
    probe = Request(
        window,
        window.network,
        lambda path: result.setText(path or "未找到 FFmpeg，请检查路径"),
        result.setText,
    )
    detect.clicked.connect(lambda: probe.start(find_ffmpeg, ff.text().strip()))
    logs = QPushButton("打开日志目录")
    logs.clicked.connect(
        lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(cfg.root / "logs")))
    )
    manual = QPushButton("手动输入并验证 Cookie")
    manual.clicked.connect(window.focus_account)

    def choose(field):
        path = (
            QFileDialog.getExistingDirectory(w, "下载目录", field.text())
            if field is folder
            else QFileDialog.getOpenFileName(w, "选择 FFmpeg", field.text())[0]
        )
        if path:
            field.setText(path)

    for title, field in [("下载目录", folder), ("FFmpeg 路径", ff)]:
        row = QHBoxLayout()
        row.addWidget(field)
        browse = QPushButton("选择…")
        browse.clicked.connect(lambda _, f=field: choose(f))
        row.addWidget(browse)
        if field is folder:
            save_path = QPushButton("保存", objectName="primary")
            save_path.clicked.connect(save_directory)
            row.addWidget(save_path)
        (form if field is folder else advanced).addRow(title, row)
    form.addRow(folder_status)
    advanced.addRow(detect, result)
    advanced.addRow(logs)
    advanced.addRow(manual)
    form = section(1, "下载内容")
    jobs = Stepper(minimum=1, maximum=10, value=d["max_concurrent"])
    interval = Stepper(minimum=5, maximum=60, value=d["monitor_interval"])
    quality = QComboBox()
    quality.addItems(["4K", "1080p", "720p", "仅音频"])
    quality.setCurrentText(d["default_quality"])
    form.addRow("并发下载数", jobs)
    form.addRow("默认画质", quality)
    options = {}
    for key, title in [
        ("cover", "保存封面"),
        ("subtitles", "下载可用字幕"),
        ("danmaku", "下载弹幕"),
        ("restore_monitor", "启动时自动恢复监控"),
    ]:
        if key == "restore_monitor":
            form = section(2, "监控与托盘")
        options[key] = Switch(title)
        options[key].setChecked(d[key])
        form.addRow(options[key])
    form.addRow("监控间隔（分钟）", interval)
    tray = Switch("关闭窗口时隐藏到系统托盘")
    tray.setChecked(d.get("close_to_tray", True))
    form.addRow(tray)
    enabled = Switch("启用后台轮询（立即生效）")
    enabled.setChecked(not window.monitor.paused)
    enabled.clicked.connect(lambda checked: window.monitor.set_paused(not checked))
    window.monitor.changed.connect(
        lambda: enabled.setChecked(not window.monitor.paused)
    )
    form.addRow(enabled)
    form = section(3, "快捷键")
    for key, title in [
        ("Ctrl+K", "搜索用户"),
        ("Ctrl+L", "解析链接"),
        ("Ctrl+4", "推荐视频"),
    ]:
        form.addRow(title, QLabel(key, objectName="keycap"))
    window.settings_status = status = QLabel()
    status.setWordWrap(True)
    panels[0].addWidget(status)
    clear.clicked.connect(window.logout)

    def save(status):
        try:
            cfg.save(
                download_dir=directory(),
                ffmpeg_path=ff.text().strip(),
                default_quality=quality.currentText(),
                max_concurrent=jobs.value(),
                monitor_interval=interval.value(),
                close_to_tray=tray.isChecked(),
                **{key: c.isChecked() for key, c in options.items()},
            )
        except (OSError, ValueError) as exc:
            status.setText(str(exc))
        else:
            manager.pump()
            for page in [*window.video_pages, window.search, window.popular]:
                page.quality.setCurrentText(quality.currentText())
            window.monitor_page.interval.setValue(interval.value())
            window.monitor_page.quality.setCurrentText(quality.currentText())
            status.setText("设置已保存")

    def login():
        text = cookie.text().strip()
        cookie.clear()
        window.login_dialog.begin(text)

    confirm.setEnabled(False)
    cookie.textChanged.connect(lambda text: confirm.setEnabled(bool(text.strip())))
    confirm.clicked.connect(login)
    for panel in [*panels[1:3], panels[4]]:
        button = QPushButton("保存设置", objectName="primary")
        feedback = QLabel()
        feedback.setWordWrap(True)
        panel.addWidget(button, 0, Qt.AlignRight)
        panel.addWidget(feedback)
        button.clicked.connect(lambda _, label=feedback: save(label))
    window.preferences = {
        "download_dir": folder,
        "ffmpeg_path": ff,
        "max_concurrent": jobs,
        "monitor_interval": interval,
        "default_quality": quality,
        "close_to_tray": tray,
        **options,
    }
    window.preference_actions = {
        "directory": lambda: choose(folder),
        "binary": lambda: choose(ff),
        "detect": detect.click,
        "logs": logs.click,
        "save": lambda: save(status),
        "path": save_directory,
    }
    window.preference_messages = (status, folder_status, result)
    return shell


def legacy_files(rows):
    results = []
    for key, path in rows:
        try:
            stat = Path(path).stat()
        except OSError:
            continue
        results.append((stat.st_size, int(stat.st_mtime), key, path))
    return results

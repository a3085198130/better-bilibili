"""Local React view. Only export the active page's presentation data."""

import json
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QUrl, Slot
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QAbstractButton, QProgressBar

from .player import show_player
from .sidebar import names

INDEX = Path(__file__).resolve().parents[2] / "frontend/dist/index.html"


class LocalPage(QWebEnginePage):
    def acceptNavigationRequest(self, url, kind, main):
        return main and url == QUrl.fromLocalFile(
            str(INDEX.parent.parent / "shell.html")
        )

    def createWindow(self, kind):
        return None


class Desktop(QObject):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        from collections import deque
        from time import time

        self.activity = deque(maxlen=100)
        w.monitor.checked.connect(
            lambda msg: self.activity.appendleft((int(time()), msg))
        )
        w.monitor.notification.connect(
            lambda msg: self.activity.appendleft((int(time()), msg))
        )
        self.view = QWebEngineView(w.centralWidget())
        page = LocalPage(self.view)
        from PySide6.QtCore import QFile, QIODevice
        from PySide6.QtWebEngineCore import QWebEngineScript

        lib = QFile(":/qtwebchannel/qwebchannel.js")
        if not lib.open(QIODevice.ReadOnly):
            raise RuntimeError("Qt WebChannel resource missing")
        script = QWebEngineScript()
        script.setWorldId(QWebEngineScript.MainWorld)
        script.setInjectionPoint(QWebEngineScript.DocumentCreation)
        script.setSourceCode(bytes(lib.readAll()).decode())
        page.scripts().insert(script)
        assets = INDEX.parent / "assets"
        css = next(assets.glob("*.css")).read_text(encoding="utf8")
        js = next(assets.glob("*.js")).read_text(encoding="utf8")
        bundle = QWebEngineScript()
        bundle.setWorldId(QWebEngineScript.MainWorld)
        bundle.setInjectionPoint(QWebEngineScript.DocumentReady)
        bundle.setSourceCode(
            "const style=document.createElement('style');style.textContent="
            + json.dumps(css)
            + ";document.head.append(style);\n"
            + js
        )
        page.scripts().insert(bundle)
        self.view.setContextMenuPolicy(Qt.NoContextMenu)
        self.view.setPage(page)
        page.settings().setAttribute(
            QWebEngineSettings.LocalContentCanAccessRemoteUrls, True
        )
        self.channel = QWebChannel(page)
        self.channel.registerObject("desktop", self)
        page.setWebChannel(self.channel)
        self.view.setGeometry(w.centralWidget().rect())
        w.centralWidget().installEventFilter(self)
        self.view.load(QUrl.fromLocalFile(str(INDEX.parent.parent / "shell.html")))
        self.view.show()
        self.view.raise_()
        self.buttons = {}
        w.stack.currentChanged.connect(self.route)
        self.route(w.stack.currentIndex())

    def eventFilter(self, obj, event):
        from PySide6.QtCore import QEvent

        if event.type() == QEvent.Resize:
            self.view.setGeometry(obj.rect())
        return False

    def route(self, i):
        self.view.show()
        if self.view.isVisible():
            self.view.raise_()
            self.view.setFocus()

    def table(self, t):
        rows = []
        for r in range(t.rowCount()):
            cells = []
            for c in range(t.columnCount()):
                item = t.item(r, c)
                widget = t.cellWidget(r, c)
                if isinstance(widget, QProgressBar):
                    cells.append(str(widget.value()) + "%")
                elif widget:
                    actions = []
                    for b in (
                        [widget]
                        if isinstance(widget, QAbstractButton)
                        else widget.findChildren(QAbstractButton)
                    ):
                        key = str(id(b))
                        self.buttons[key] = b
                        actions.append(
                            [
                                key,
                                b.text() or ("已启用" if b.isChecked() else "已暂停"),
                                b.isEnabled(),
                            ]
                        )
                    cells.append(actions)
                else:
                    cells.append(item.text() if item else "")
            rows.append(cells)
        return {
            "headers": [
                t.horizontalHeaderItem(i).text() for i in range(t.columnCount())
            ],
            "rows": rows,
        }

    def media(self, i):
        w = self.w
        return {
            1: w.search,
            4: w.popular,
            2: w.uploader,
            6: w.video_pages[1],
            7: w.video_pages[2],
        }[i]

    @Slot(result=str)
    def snapshot(self):
        w = self.w
        if w.manager.closing:
            return "{}"
        self.buttons = {}
        i = w.stack.currentIndex()
        d = {
            "i": i,
            "names": names,
            "account": w.sidebar.name,
            "status": w.home.badge.text().replace("●", "").strip(),
            "count": len(w.manager.active),
            "unread": not w.sidebar.unread.isHidden(),
            "quality": w.cfg.data["default_quality"],
            "paused": w.monitor.paused,
        }
        if i == 0:
            d["stats"] = [v.text() for v in w.home.values[:3]] + [w.home.latest]
        elif i == 11:
            from PySide6.QtWidgets import QComboBox, QLineEdit, QSpinBox

            prefs = {}
            for key, control in w.preferences.items():
                if isinstance(control, QLineEdit):
                    prefs[key] = control.text()
                elif isinstance(control, QSpinBox):
                    prefs[key] = control.value()
                elif isinstance(control, QComboBox):
                    prefs[key] = control.currentText()
                else:
                    prefs[key] = control.isChecked()
            d.update(
                prefs=prefs,
                category=w.categories.checkedId(),
                info=w.account_hint.text(),
                feedback=[label.text() for label in w.preference_messages],
            )
        elif i in (1, 2, 4, 6, 7):
            p = self.media(i)
            feed = i in (1, 4)
            keys = p.videos if feed else p.items
            d.update(
                videos=[p.videos[k] for k in keys if k in p.videos],
                page=p.page,
                prev=p.prev.isEnabled(),
                next=p.next.isEnabled(),
                message=(
                    p.empty.label.text() if not p.empty.isHidden() else p.info.text()
                )
                if feed
                else p.message.text(),
            )
            if feed:
                d["authors"] = getattr(p, "authors", [])
            else:
                combo = p.group_box if i == 2 else p.folders
                if i == 7 and combo.count():
                    d["cards"] = getattr(p, "creator", {}).get("cards", [])
                if not combo.isHidden():
                    d.update(
                        groups=[combo.itemText(n) for n in range(combo.count())],
                        group=combo.currentIndex(),
                    )
                if i == 2 and p.uid:
                    d.update(
                        profile=p.creator,
                        watch=p.watch.text(),
                        follow=p.follow.text(),
                        metrics=[[a.property("amount"), b] for a, b in p.numbers],
                        tab=p.tab,
                        tabs=[p.tabs.button(n).text() for n in range(3)],
                    )
        elif i in (3, 5, 9, 10):
            t = {
                3: w.live.table,
                5: w.downloads.tasks,
                9: w.friends.table,
                10: w.monitor_page.list,
            }[i]
            if i != 5:
                d.update(self.table(t))
            if i == 3:
                d["message"] = w.live.message.text()
            if i == 9:
                d.update(
                    remote=w.friends.types.currentIndex(),
                    message=w.friends.empty.label.text()
                    if not t.rowCount()
                    else w.friends.info.text(),
                    prev=w.friends.prev.isEnabled(),
                    next=w.friends.next.isEnabled(),
                )
            if i == 5:
                d["tasks"] = [
                    {
                        "id": k,
                        "title": t or bv,
                        "author": a,
                        "cover": c,
                        "quality": q,
                        "status": status,
                        "path": path,
                        "size": size,
                        "date": date,
                        "error": error,
                        "part": part,
                        "progress": w.downloads.live.get(k, (0, 0, -1)),
                    }
                    for k, bv, t, a, c, q, status, path, size, date, error, part in w.manager.db.execute(
                        """SELECT d.id,d.bvid,v.title,c.name,v.cover,d.quality,d.status,d.path,
                        d.size_bytes,d.completed_at,d.error,json_extract(d.options,'$.part')
                        FROM DownloadTask d LEFT JOIN Video v USING(bvid)
                        LEFT JOIN Creator c USING(uid) ORDER BY d.id DESC"""
                    )
                ]
            if i == 10:
                d["interval"] = w.cfg.data["monitor_interval"]
                d["rules"] = w.manager.db.execute(
                    "SELECT name,enabled,last_check_time,error,auto_download,interval_minutes,cast(uid as text),avatar,quality,last_time,last_seen_bvid FROM MonitorRule ORDER BY last_check_time DESC"
                ).fetchall()
                from time import time

                d["authorQuality"] = w.cfg.data.get("author_quality", d["quality"])
                d["authorAuto"] = w.cfg.data.get("author_auto", True)
                d["gap"] = w.monitor.gap
                d["cooldown"] = w.monitor.cooldown if time() < w.monitor.cooldown else 0
                d["busy"] = [
                    str(uid)
                    for uid, stop in w.monitor.jobs.values()
                    if not stop.is_set()
                ]
                d["activity"] = list(self.activity)
                d["running"] = len(w.monitor.jobs)
        elif i == 8:
            n = w.notifications.list
            d["notes"] = [
                [n.item(k).data(Qt.UserRole)[0], n.item(k).text()]
                for k in range(n.count())
            ]
        return json.dumps(d, ensure_ascii=False)

    @Slot(str, str)
    def act(self, action, raw):
        w = self.w
        if w.manager.closing:
            return
        v = json.loads(raw)
        i = w.stack.currentIndex()
        if action == "nav" and v in range(12):
            w.navigate(v)
        elif action == "space":
            w.open_space(str(v))
        elif action == "account":
            w.focus_account() if w.sidebar.name else w.login_dialog.begin()
        elif action == "logout":
            w.logout()
        elif action == "logs":
            w.floating.show_logs()
        elif action == "folder":
            w.floating.open_folder()
        elif i == 5 and action == "task":
            key, command = v
            row = w.manager.db.execute(
                "SELECT path,status FROM DownloadTask WHERE id=?", (key,)
            ).fetchone()
            if not row:
                return
            if command in ("delete", "retry", "resume", "cancel", "pause"):
                w.downloads.control(key, command)
            elif row[1] == "completed" and row[0]:
                path = Path(row[0])
                if command == "folder":
                    w.downloads.open_folder(row[0])
                elif (
                    command == "play"
                    and path.suffix.lower()
                    in (".mp4", ".m4a", ".webm", ".mkv", ".mp3", ".flac")
                    and path.is_file()
                ):
                    show_player(w, path.name, path=path)
        elif i == 5 and action == "sync":
            w.downloads.refresh()
        elif action == "button":
            from shiboken6 import isValid

            b = self.buttons.get(v)
            if b and isValid(b):
                b.click()
        elif i == 11:
            from PySide6.QtWidgets import QComboBox, QLineEdit, QSpinBox

            if action == "category" and w.categories.button(v):
                w.categories.button(v).click()
            elif action == "login":
                w.login_dialog.begin()
            elif action == "setting":
                key, value = v
                control = w.preferences[key]
                if isinstance(control, QLineEdit):
                    control.setText(value)
                elif isinstance(control, QSpinBox):
                    control.setValue(int(value))
                elif isinstance(control, QComboBox):
                    control.setCurrentText(value)
                else:
                    control.setChecked(bool(value))
                w.preference_messages[0].clear()
            elif action == "preference" and v in w.preference_actions:
                w.preference_actions[v]()
        elif i == 5 and action == "filter":
            w.downloads.filters.setCurrentIndex(v)
        elif i == 3:
            if action == "query":
                w.live.mode.setCurrentIndex(v[1])
                w.live.field.setText(v[0])
                w.live.lookup()
            elif action == "refresh":
                w.live.refresh()
        elif i == 10:
            p = w.monitor_page
            if action == "refresh":
                p.refresh()
            elif action == "checkAll":
                for uid in w.monitor.timers:
                    w.monitor.check(uid, notify=False)
            elif action == "rule":
                uid = int(v[0])
                if not w.manager.db.execute(
                    "SELECT 1 FROM MonitorRule WHERE uid=?", (uid,)
                ).fetchone():
                    return
                if v[1] == "remove":
                    w.monitor.remove(uid)
                elif v[1] == "check":
                    w.monitor.check(uid)
                elif v[1] == "toggle":
                    w.monitor.set_enabled(uid, bool(v[2]))
                elif v[1] == "save":
                    w.monitor.save(uid, int(v[2]), v[3], bool(v[4]), bool(v[5]))
            elif action == "defaults" and 5 <= v[0] <= 60 and 3 <= v[1] <= 120:
                w.cfg.save(
                    monitor_interval=v[0],
                    author_gap=v[1],
                    author_quality=v[2],
                    author_auto=bool(v[3]),
                )
                w.monitor.gap = v[1]
                p.interval.setValue(v[0])
            elif action == "clearActivity":
                self.activity.clear()
            elif action == "pause":
                w.monitor.set_paused(not w.monitor.paused)
            elif action == "add":
                p.field.setText(v[0])
                p.interval.setValue(v[1])
                p.quality.setCurrentText(v[2])
                p.auto.setChecked(v[3])
                p.history.setChecked(v[4])
                p.add()
        elif i == 9:
            if action == "remote":
                w.friends.types.setCurrentIndex(v)
            elif action == "refresh":
                w.friends.start()
            elif action in ("prev", "next"):
                getattr(w.friends, action).click()
        elif i == 8:
            n = w.notifications
            if action == "clear":
                n.clear()
            elif action == "read":
                n.read()
            elif action == "note":
                for k in range(n.list.count()):
                    item = n.list.item(k)
                    if item.data(Qt.UserRole)[0] == v:
                        n.open_item(item)
                        break
        elif i in (1, 2, 4, 6, 7):
            p = self.media(i)
            if action in ("prev", "next"):
                getattr(p, action).click()
            elif action == "query" and i == 1:
                p.types.setCurrentIndex(v[1])
                p.query.setText(v[0])
                p.go.click()
            elif action == "refresh":
                p.start()
            elif action == "group" and i in (2, 7):
                combo = p.group_box if i == 2 else p.folders
                combo.setCurrentIndex(v)
                combo.activated.emit(v)
            elif action == "preview" and v in p.videos and str(v).isalnum():
                show_player(w, p.videos[v].get("title") or v, bv=v)
            elif action == "download":
                p.quality.setCurrentText(v[1])
                videos = {k: p.videos[k] for k in v[0] if k in p.videos}
                if videos and w.downloads.enqueue(p, videos):
                    w.navigate(5)
            elif i == 2:
                if action == "query":
                    w.open_space(v[0])
                elif action == "tab":
                    p.tabs.button(v).click()
                elif action in ("watch", "follow", "every", "copy"):
                    getattr(p, action).click()

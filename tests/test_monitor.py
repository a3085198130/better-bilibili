from threading import Event

from PySide6.QtWidgets import QSystemTrayIcon

from better_bilibili.core import monitor
from better_bilibili.models.database import connect
from better_bilibili.ui.main_window import MainWindow
from better_bilibili.utils.config import Config


def test_monitor(tmp_path, qtbot, monkeypatch):
    db = connect(tmp_path)
    cfg = Config(tmp_path, tmp_path)
    videos = [{"bvid": "BV1", "title": "旧", "created": 1}]

    def fake(uid, page, order):
        return uid, page, order, {"mid": uid, "name": "UP"}, videos.copy(), len(videos)

    monkeypatch.setattr(monitor, "fetch", fake)
    w = MainWindow(cfg, db)
    qtbot.addWidget(w)
    w.show()
    m = w.monitor
    messages = []
    m.notification.connect(messages.append)
    monkeypatch.setattr(w.manager, "pump", lambda: None)

    def wait():
        qtbot.waitUntil(lambda: not m.jobs and not m.pool.activeThreadCount())

    def count(table):
        return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]

    m.save(12, 5, "720p", True)
    wait()
    assert m.timers[12].interval() == 300000
    assert not count("Notification") and not count("DownloadTask")
    assert db.execute("select last_seen_bvid from MonitorRule").fetchone() == ("BV1",)
    videos.insert(0, {"bvid": "BV2", "title": "新", "created": 2})
    m.timers[12].timeout.emit()
    wait()
    m.check(12)
    wait()
    assert db.execute("select source from Video").fetchall() == [("monitor",)]
    assert db.execute("select quality from DownloadTask").fetchall() == [("720p",)]
    assert len(messages) == count("Notification") == w.notifications.list.count() == 1
    assert not w.sidebar.unread.isHidden()
    w.notifications.read()
    assert w.sidebar.unread.isHidden()
    w.tray.toggle.trigger()
    assert m.paused and not m.timers
    m.save(12, 10, "4K")
    w.tray.toggle.trigger()
    wait()
    assert m.timers[12].interval() == 600000
    m.remove(12)
    videos.insert(0, {"bvid": "BV3", "title": "最新", "created": 3})
    m.save(13, 15, "1080p", download_latest=True)
    wait()
    assert count("Notification") == 2

    def fail(*args):
        raise ValueError("HTTP 412")

    monkeypatch.setattr(monitor, "fetch", fail)
    m.check(13)
    wait()
    assert db.execute("select last_seen_bvid,error from MonitorRule").fetchone() == (
        "BV3",
        "HTTP 412",
    )
    assert m.resume.isActive()
    assert m.cooldown == cfg.data["monitor_resume_at"]
    m.check(13)
    assert not m.jobs
    m.cooldown = 0
    gate = Event()

    def slow(*args):
        gate.wait(1)
        return fake(*args)

    monkeypatch.setattr(monitor, "fetch", slow)
    m.check(13)
    m.remove(13)
    gate.set()
    wait()
    assert not count("MonitorRule")
    with monkeypatch.context() as patch:
        patch.setattr(QSystemTrayIcon, "isVisible", lambda self: True)
        patch.setattr(
            QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True)
        )
        w.close()
        assert not w.isVisible() and not m.closing
        w.tray.restore()
        assert w.isVisible()
    w.tray.hide()
    w.close()
    db.close()


def test_restart_empty_space(tmp_path, qtbot, monkeypatch):
    cfg = Config(tmp_path, tmp_path)
    db = connect(tmp_path)
    videos = []
    monkeypatch.setattr(
        monitor,
        "fetch",
        lambda uid, page, order: (
            uid,
            page,
            order,
            {"name": "UP", "mid": uid},
            list(videos),
            len(videos),
        ),
    )
    first = MainWindow(cfg, db)
    qtbot.addWidget(first)
    first.monitor.save(123, 15, "1080p", False)
    qtbot.waitUntil(
        lambda: not first.monitor.jobs and not first.monitor.pool.activeThreadCount()
    )
    assert db.execute("select last_seen_bvid from MonitorRule").fetchone() == ("",)
    first.monitor.set_paused(True)
    first.tray.hide()
    first.close()
    videos.append({"bvid": "BV3", "title": "first", "created": 3})
    second = MainWindow(cfg, db)
    qtbot.addWidget(second)
    assert second.monitor.paused and not second.monitor.timers
    popups = []
    with monkeypatch.context() as patch:
        patch.setattr(QSystemTrayIcon, "isVisible", lambda self: True)
        patch.setattr(QSystemTrayIcon, "supportsMessages", staticmethod(lambda: True))
        patch.setattr(
            QSystemTrayIcon,
            "showMessage",
            lambda self, title, text, *args: popups.append(text),
        )
        second.monitor.set_paused(False)
        qtbot.waitUntil(
            lambda: (
                not second.monitor.jobs and not second.monitor.pool.activeThreadCount()
            )
        )
        assert len(popups) == 1 and "BV3" in popups[0]
    second.tray.hide()
    second.close()
    db.close()


def test_boundary_and_restart(tmp_path, qtbot, monkeypatch):
    from better_bilibili.core.downloader import DownloadManager
    from better_bilibili.core.monitor_manager import MonitorManager

    cfg = Config(tmp_path, tmp_path)
    db = connect(tmp_path)
    manager = DownloadManager(cfg, db)
    monkeypatch.setattr(manager, "pump", lambda: None)
    videos = []

    def item(key, t):
        return {"bvid": key, "title": key, "created": t}

    videos.extend([item("BVpin", 1), item("BV1", 10), item("BV2", 10)])
    monkeypatch.setattr(
        monitor,
        "fetch",
        lambda uid, page, sort: (
            uid,
            page,
            sort,
            {"name": "UP", "mid": uid},
            list(videos),
            len(videos),
        ),
    )
    m = MonitorManager(manager)
    m.save(100)
    qtbot.waitUntil(lambda: not m.jobs)
    assert db.execute(
        "SELECT interval_minutes,quality,auto_download,last_seen_bvid FROM MonitorRule"
    ).fetchone() == (15, "1080p", 1, "BV1")
    assert db.execute("SELECT count(*) FROM DownloadTask").fetchone() == (0,)
    m.shutdown()
    videos.append(item("BV3", 10))
    m = MonitorManager(manager)
    qtbot.waitUntil(lambda: not m.jobs)
    assert m.timers[100].interval() == 900000
    assert db.execute("SELECT bvid FROM DownloadTask").fetchall() == [("BV3",)]
    videos[:] = [item("BV4", 11), item("BV4", 11), item("BVold", 9)]
    for _ in range(2):
        m.check(100)
        qtbot.waitUntil(lambda: not m.jobs)
    assert db.execute("SELECT bvid FROM DownloadTask ORDER BY id").fetchall() == [
        ("BV3",),
        ("BV4",),
    ]
    assert db.execute("SELECT count(*) FROM Notification").fetchone() == (2,)
    videos[:] = [item("BV5", 15), item("BV6", 14)]
    m.save(101, download_latest=True, auto_download=False)
    qtbot.waitUntil(lambda: not m.jobs)
    assert db.execute(
        "SELECT bvid FROM DownloadTask ORDER BY id DESC LIMIT 1"
    ).fetchone() == ("BV5",)
    assert db.execute("SELECT count(*) FROM DownloadTask").fetchone() == (3,)
    m.shutdown()
    db.close()


def test_old_monitor_schema(tmp_path):
    import sqlite3

    db = sqlite3.connect(tmp_path / "app.db")
    db.executescript("""
    CREATE TABLE Creator(uid INTEGER PRIMARY KEY,name TEXT,avatar TEXT);
    INSERT INTO Creator VALUES(4,'UP','face');
    CREATE TABLE MonitorRule(uid INTEGER PRIMARY KEY,interval INTEGER,enabled INTEGER,auto_download INTEGER,last_bvid TEXT,checked INTEGER);
    INSERT INTO MonitorRule VALUES(4,25,0,0,'BV4',987);
    """)
    db.close()
    for _ in range(2):
        db = connect(tmp_path)
        assert db.execute(
            "SELECT uid,name,avatar,interval_minutes,enabled,auto_download,last_seen_bvid,last_check_time FROM MonitorRule"
        ).fetchone() == (4, "UP", "face", 25, 0, 0, "BV4", 987)
        db.close()


def test_two_way(tmp_path, qtbot, monkeypatch):
    from PySide6.QtWidgets import QMessageBox, QPushButton

    db = connect(tmp_path)
    w = MainWindow(Config(tmp_path, tmp_path), db)
    qtbot.addWidget(w)
    w.monitor.set_paused(True)
    w.uploader.render((123, 1, "pubdate", {"name": "测试", "mid": 123}, [], 0))
    page = w.monitor_page
    page.field.setText("https://space.bilibili.com/123")
    page.add()
    assert w.uploader.watch.text() == "不再监控"
    page.list.cellWidget(0, 4).click()
    assert w.uploader.watch.text() == "开始监控"
    w.uploader.watch.click()
    assert page.list.cellWidget(0, 4).isChecked()
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)
    next(
        b
        for b in page.list.cellWidget(0, 5).findChildren(QPushButton)
        if b.text() == "取消监控"
    ).click()
    assert page.list.rowCount() == 0 and w.uploader.watch.text() == "开始监控"
    w.tray.hide()
    w.close()
    db.close()

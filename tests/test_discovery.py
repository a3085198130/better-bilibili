import json
import threading

import httpx
from PySide6.QtWidgets import QDialog, QMessageBox

from better_bilibili.core import discovery
from better_bilibili.models.database import connect
from better_bilibili.ui.main_window import MainWindow
from better_bilibili.utils.config import Config
from better_bilibili.workers.download_worker import DownloadWorker


def test_discovery_api(monkeypatch):
    monkeypatch.setattr(
        discovery, "request", lambda c, p, params=None: c.get(p, params=params)
    )
    monkeypatch.setattr(discovery, "cookie_value", lambda: "SESSDATA=sample")

    def handler(req):
        path = req.url.path
        if path.endswith("nav"):
            return httpx.Response(
                200,
                json={
                    "code": -101,
                    "data": {
                        "wbi_img": {
                            "img_url": "a" * 32 + ".png",
                            "sub_url": "b" * 32 + ".png",
                        }
                    },
                },
            )
        if path.endswith("type"):
            assert "w_rid" in req.url.params
            data = {
                "numPages": 2,
                "result": [
                    {
                        "bvid": "BVabc",
                        "title": "<em>例</em>&amp;",
                        "author": "UP",
                        "mid": 4,
                        "uname": "作者",
                    }
                ],
            }
        elif path.endswith("followings"):
            assert req.headers["cookie"] == "SESSDATA=sample"
            data = {"list": [{"mid": 4}], "total": 1}
        elif path.endswith("room_init"):
            data = {"uid": 4}
        else:
            assert req.url.params["uids[]"] == "4"
            data = {
                "4": {"room_id": 9, "uname": "主播", "title": "直播", "live_status": 1}
            }
        return httpx.Response(200, json={"code": 0, "data": data})

    transport = httpx.MockTransport(handler)
    for mode, key, expected in [
        ("video", "title", "例&"),
        ("bili_user", "name", "作者"),
        ("following", "mid", 4),
    ]:
        rows, more = discovery.browse(mode, "4", 1, transport=transport)
        assert rows[0][key] == expected
        assert more == (mode != "following")
    assert discovery.rooms([], 9, transport=transport)["4"]["status"] == 1


def test_native_pages(tmp_path, qtbot, monkeypatch):
    db = connect(tmp_path)
    cfg = Config(tmp_path, tmp_path)
    cfg.save(danmaku=True)
    w = MainWindow(cfg, db)
    qtbot.addWidget(w)
    w.show()

    def browse(mode, keyword, page):
        assert threading.current_thread() != threading.main_thread()
        return [
            {
                "title": "测试",
                "bvid": "BV123",
                "creator": {"mid": 123, "name": "作者"},
                "play": 100,
                "duration": 12,
            }
        ], False

    monkeypatch.setattr(discovery, "browse", browse)
    monkeypatch.setattr(QDialog, "exec", lambda self: 1)
    monkeypatch.setattr(
        DownloadWorker, "download", lambda self: setattr(self, "error", "测试错误")
    )
    w.navigate(6)
    assert w.gates[0].currentIndex() == 0
    w.navigate(1)
    w.search.query.setText("测试")
    w.search.go.click()
    qtbot.waitUntil(lambda: bool(w.search.checks))
    w.search.all.click()
    w.search.batch.click()
    qtbot.waitUntil(lambda: not w.manager.active)
    assert json.loads(db.execute("SELECT options FROM DownloadTask").fetchone()[0])[
        "danmaku"
    ]
    assert w.notifications.list.count() == 1
    w.downloads.filters.setCurrentIndex(2)
    assert not w.downloads.tasks.rowCount()
    w.downloads.filters.setCurrentIndex(3)
    assert w.downloads.tasks.rowCount() == 1
    w.navigate(4)
    qtbot.waitUntil(lambda: bool(w.popular.checks))
    w.navigate(3)
    room = {"room": 99, "name": "作者", "title": "连线", "online": 11, "status": 0}
    monkeypatch.setattr(discovery, "rooms", lambda *args: {"123": room.copy()})
    w.live.field.setText("99")
    w.live.lookup()
    qtbot.waitUntil(lambda: bool(w.live.preview))
    w.live.toggle("123")
    room["status"] = 1
    w.live.refresh()
    qtbot.waitUntil(lambda: w.notifications.list.count() == 2)
    w.live.checked({"123": room})
    assert w.notifications.list.count() == 2
    w.monitor.set_paused(True)
    w.monitor.save(123)
    assert w.friends.table.rowCount() == 1
    w.monitor.remove(123)
    assert not w.friends.table.rowCount()
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)
    w.notifications.clear()
    assert not w.notifications.list.count()
    w.tray.hide()
    w.close()
    db.close()

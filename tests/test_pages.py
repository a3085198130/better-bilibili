import httpx
from PySide6.QtWidgets import QCheckBox, QDialog, QProgressBar

from better_bilibili.core import personal
from better_bilibili.models.database import connect
from better_bilibili.ui.main_window import MainWindow
from better_bilibili.ui.pages import downloads, uploader
from better_bilibili.utils.config import Config


def test_pages(tmp_path, qtbot, monkeypatch):
    db = connect(tmp_path)
    w = MainWindow(Config(tmp_path, tmp_path), db)
    qtbot.addWidget(w)
    w.resize(1000, 680)
    w.show()
    monkeypatch.setattr(personal, "cookie_value", lambda: "SESSDATA=example")
    monkeypatch.setattr(downloads, "cookie_value", personal.cookie_value)
    monkeypatch.setattr(
        personal,
        "request",
        lambda client, path, params: client.get(path, params=params),
    )

    def handler(req):
        assert req.headers["cookie"] == "SESSDATA=example"
        v = {
            "title": "示例",
            "bvid": "BV123",
            "duration": 122,
            "owner": {"mid": 45, "name": "UP"},
        }
        data = {
            "nav": {"isLogin": True, "uname": "用户", "mid": 9},
            "video": {"list": [v]},
            "list-all": {
                "list": [{"id": 1, "title": "收藏1"}, {"id": 2, "title": "收藏2"}]
            },
            "list": {"medias": [v], "info": {"media_count": 1}},
        }
        return httpx.Response(
            200, json={"code": 0, "data": data[req.url.path.split("/")[-1]]}
        )

    monkeypatch.setattr(
        uploader,
        "library",
        lambda *args: personal.library(*args, transport=httpx.MockTransport(handler)),
    )
    for index, page in enumerate(w.video_pages[1:], 6):
        w.navigate(index)
        page.search.click()
        qtbot.waitUntil(lambda p=page: p.grid.rowCount() == 1)
        assert page.grid.item(0, 4).text() == "2:02"
        page.all.click()
        assert page.selected == {"BV123"}
    fav = w.video_pages[2]
    fav.folders.setCurrentIndex(1)
    fav.folders.activated.emit(1)
    qtbot.waitUntil(lambda: fav.uid == (9, 2))
    assert not fav.selected
    fav.all.click()
    monkeypatch.setattr(QDialog, "exec", lambda self: 1)
    monkeypatch.setattr(w.manager, "pump", lambda: w.manager.changed.emit())
    fav.download.click()
    assert w.stack.currentIndex() == 5
    assert isinstance(w.downloads.tasks.cellWidget(0, 2), QProgressBar)
    assert db.execute("SELECT uid FROM Video").fetchone() == (45,)
    w.monitor.set_paused(True)
    w.navigate(10)
    m = w.monitor_page
    m.field.setText("https://space.bilibili.com/123")
    m.add()
    assert m.list.rowCount() == 1
    m.list.cellWidget(0, 4).click()
    assert db.execute("SELECT enabled FROM MonitorRule").fetchone() == (0,)
    w.navigate(11)
    assert any(
        "托盘" in c.text() for c in w.stack.currentWidget().findChildren(QCheckBox)
    )
    for page in w.video_pages[1:]:
        page.reset_account()
        assert not page.selected and not page.grid.rowCount()
    w.tray.hide()
    w.close()
    db.close()


def test_liked_video_formats(monkeypatch):
    import pytest

    rows = [
        {"bvid": f"BV{i}", "title": "测试", "owner": {"mid": 1, "name": "作者"}}
        for i in range(21)
    ]
    assert personal.liked_videos(rows) == rows
    assert personal.liked_videos({"list": None}) == []
    assert personal.liked_videos({"list": [None, {}, rows[0]]}) == rows[:1]
    with pytest.raises(ValueError, match="点赞列表"):
        personal.liked_videos({"unexpected": 1})
    monkeypatch.setattr(personal, "cookie_value", lambda: "SESSDATA=test")
    monkeypatch.setattr(
        personal,
        "request",
        lambda client, path, params: client.get(path, params=params),
    )

    def handle(req):
        data = (
            {"isLogin": True, "mid": 9, "uname": "用户"}
            if req.url.path.endswith("/nav")
            else {"list": rows}
        )
        return httpx.Response(200, json={"code": 0, "data": data})

    result = personal.library("likes", 2, transport=httpx.MockTransport(handle))
    assert result[5] == 21
    assert [v["bvid"] for v in result[4]] == ["BV20"]

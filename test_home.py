import httpx
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from better_bilibili.models.database import connect
from better_bilibili.ui.main_window import MainWindow
from better_bilibili.utils import bilibili
from better_bilibili.utils.config import Config


def test_home(tmp_path, qtbot, monkeypatch):
    db = connect(tmp_path)
    w = MainWindow(Config(tmp_path, tmp_path), db)
    qtbot.addWidget(w)
    w.show()
    w.activateWindow()
    qtbot.waitUntil(w.isActiveWindow)
    bar = w.floating
    for key, index in [(Qt.Key_K, 1), (Qt.Key_L, 2), (Qt.Key_4, 4)]:
        qtbot.keyClick(w, key, modifier=Qt.ControlModifier)
        assert w.stack.currentIndex() == index
        assert bar.isVisible()
        if index != 4:
            assert w.focusWidget() is (
                w.search_input if index == 1 else w.uploader.input
            )
    bar.progress.click()
    assert w.stack.currentIndex() == 5
    bar.arrow.click()
    assert bar.width() == bar.height()
    bar.arrow.click()
    bar.logs.click()
    assert bar.dialog.isVisible()
    bar.dialog.close()
    monkeypatch.setattr(QMessageBox, "information", lambda *args: None)
    w.quick(7)
    assert w.stack.currentIndex() == 11
    w.navigate(0)
    with db:
        db.execute("INSERT INTO Video(bvid,title) VALUES('BV1','sample')")
        db.execute(
            "INSERT INTO DownloadTask(bvid,status,size_bytes,completed_at) VALUES('BV1','completed',1073741824,unixepoch())"
        )
    w.manager.changed.emit()
    assert [v.text() for v in w.home.values] == ["1 个", "1.00 GB", "1 个", "sample"]
    w.manager.control(1, "delete")
    assert w.home.values[0].text() == "0 个"
    assert w.home.values[3].text() == "暂无记录"
    w.tray.hide()
    w.close()
    db.close()


@pytest.mark.parametrize(
    ("value", "query"),
    [("https://www.bilibili.com/video/BV1234567890/", "bvid"), ("av123", "aid")],
)
def test_video(value, query, monkeypatch):
    def handler(req):
        assert req.url.path.endswith("/view") and query in req.url.params
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "owner": {"mid": 123, "name": "UP"},
                    "bvid": "BV1234567890",
                    "title": "video",
                },
            },
        )

    monkeypatch.setattr(
        bilibili, "request", lambda c, p, params: c.get(p, params=params)
    )
    result = bilibili.fetch(value, transport=httpx.MockTransport(handler))
    assert result[4][0]["bvid"] == "BV1234567890"

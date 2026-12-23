import json

import pytest

from better_bilibili.models.database import connect
from better_bilibili.ui.main_window import MainWindow
from better_bilibili.ui.web import INDEX, Desktop
from better_bilibili.utils.config import Config


@pytest.mark.skipif(not INDEX.exists(), reason="build frontend first")
def test_react_routes(tmp_path, qtbot, monkeypatch):
    db = connect(tmp_path)
    window = MainWindow(Config(tmp_path), db)
    qtbot.addWidget(window)
    window.resize(1200, 800)
    monkeypatch.setattr(window.popular, "start", lambda: None)
    window.desktop = web = Desktop(window)
    window.show()

    def js(code):
        result = []
        web.view.page().runJavaScript(code, result.append)
        qtbot.waitUntil(lambda: bool(result), timeout=5000)
        return result[0]

    qtbot.waitUntil(
        lambda: js("document.querySelectorAll('nav button').length") == 12,
        timeout=15000,
    )
    for index in range(12):
        js(f"document.querySelectorAll('nav button')[{index}].click()")
        qtbot.waitUntil(lambda i=index: window.stack.currentIndex() == i)
        qtbot.wait(500)
        assert js("document.querySelector('main')?.innerText.length > 0")
        assert json.loads(web.snapshot())["i"] == index
    web.act("category", "1")
    web.act("setting", json.dumps(["download_dir", str(tmp_path / "媒体")]))
    web.act("preference", json.dumps("path"))
    assert Config(tmp_path).data["download_dir"] == str(tmp_path / "媒体")
    with db:
        db.execute("INSERT INTO Video(bvid,title) VALUES('BVtest','sample')")
        db.execute(
            "INSERT INTO DownloadTask(bvid,status,error,options) VALUES('BVtest','failed','test error','{}')"
        )
    window.navigate(5)
    qtbot.waitUntil(
        lambda: js("document.querySelector('.reason')?.innerText === 'test error'")
    )
    for index in (2, 7):
        window.navigate(index)
        model = web.media(index)
        window.sidebar.name = "tester"
        creator = {"mid": 123, "name": "tester"}
        if index == 2:
            model.uid = 123
            model.creator = creator
        else:
            model.creator = {"cards": [{"name": str(n), "count": n} for n in range(4)]}
            for n in range(4):
                model.folders.addItem(str(n), n)
        model.videos = {
            f"BV{k}": {
                "bvid": f"BV{k}",
                "title": "video",
                "creator": creator,
                "duration": 31,
            }
            for k in range(4)
        }
        model.items = dict(model.videos)
        qtbot.waitUntil(lambda: js("document.querySelectorAll('.poster').length === 4"))
        assert js(
            "document.querySelectorAll('.poster')[0].offsetTop === document.querySelectorAll('.poster')[3].offsetTop"
        )
        if index == 7:
            js("document.querySelector('.switch button:last-child').click()")
            qtbot.waitUntil(
                lambda: js("document.querySelectorAll('.album').length===4")
            )
            assert js(
                "document.querySelectorAll('.album')[0].offsetTop===document.querySelectorAll('.album')[2].offsetTop && document.querySelectorAll('.album')[3].offsetTop>document.querySelectorAll('.album')[0].offsetTop"
            )
        window.sidebar.name = ""
        window.navigate(0)
        qtbot.waitUntil(lambda: js("!document.querySelector('.poster')"))
    window.monitor.set_paused(True)
    window.monitor.save(123)
    window.navigate(10)
    qtbot.waitUntil(
        lambda: js(
            "!!document.querySelector('.center>header button:nth-last-child(2)')"
        )
    )
    js("document.querySelector('.center>header button:nth-last-child(2)').click()")
    qtbot.waitUntil(lambda: js("!!document.querySelector('.authors .authorRow')"))
    js("document.querySelector('.authors .foot .pink').click()")
    qtbot.waitUntil(lambda: "author_gap" in window.cfg.data)
    web.act("rule", json.dumps(["123", "toggle", False]))
    assert not json.loads(web.snapshot())["rules"][0][1]
    window.tray.hide()
    window.close()
    web.view.deleteLater()
    qtbot.wait(150)
    db.close()

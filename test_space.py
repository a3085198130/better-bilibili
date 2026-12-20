from threading import Event

from PySide6.QtWidgets import QDialog, QPushButton

from better_bilibili.core import monitor
from better_bilibili.models.database import connect
from better_bilibili.ui.main_window import MainWindow
from better_bilibili.utils.config import Config
from better_bilibili.workers import parse_worker


def test_space(tmp_path, qtbot, monkeypatch):
    db = connect(tmp_path)
    w = MainWindow(Config(tmp_path, tmp_path), db)
    qtbot.addWidget(w)
    w.show()
    u = w.uploader
    rows = [{"title": str(n), "bvid": f"BV{n}", "play": 23000} for n in range(31)]

    def fetch(uid, page, order, **kw):
        return (
            int(uid),
            page,
            order,
            {"name": "UP", "mid": int(uid), "fans": 1900},
            rows[30 * (page - 1) : 30 * page],
            31,
        )

    monkeypatch.setattr(parse_worker, "fetch", fetch)
    gate = Event()

    def wait(*args):
        gate.wait(1)
        return fetch(*args)

    monkeypatch.setattr(monitor, "fetch", wait)
    w.open_space(123)
    qtbot.waitUntil(lambda: u.page == 1)
    u.watch.click()
    assert db.execute("select uid from MonitorRule").fetchone() == (123,)
    assert w.monitor.timers[123].isActive() and w.monitor_page.list.rowCount() == 1
    u.watch.click()
    gate.set()
    qtbot.waitUntil(lambda: not w.monitor.jobs)
    assert (
        not w.monitor.timers and not db.execute("select * from MonitorRule").fetchone()
    )
    assert not db.execute("select * from Notification").fetchone()
    monkeypatch.setattr(QDialog, "exec", lambda _: 1)
    monkeypatch.setattr(w.manager, "pump", lambda: w.manager.changed.emit())
    u.multi.click()
    u.all.click()
    u.grid.cellWidget(0, 8).findChild(QPushButton).click()
    assert len(u.selected) == 30
    assert db.execute("select count(*) from DownloadTask").fetchone() == (1,)
    w.navigate(2)
    u.every.click()
    qtbot.waitUntil(
        lambda: db.execute("select count(*) from DownloadTask").fetchone() == (32,)
    )
    w.navigate(2)
    u.tabs.button(2).click()
    assert "登录" in u.message.text() and not u.grid.rowCount()
    monkeypatch.setattr(
        parse_worker,
        "other_tab",
        lambda *args: [("合集 A", rows[:1]), ("系列 B", rows[1:3])],
    )
    u.tabs.button(1).click()
    qtbot.waitUntil(lambda: u.grid.rowCount() == 3)
    u.choose_group(1)
    assert u.grid.rowCount() == 1
    w.tray.hide()
    w.close()
    db.close()


def test_relation_and_collections(monkeypatch):
    from urllib.parse import parse_qs

    import httpx

    from better_bilibili.core import user_space

    monkeypatch.setattr(
        user_space, "cookie_value", lambda: "SESSDATA=test; bili_jct=fake"
    )
    monkeypatch.setattr(
        user_space,
        "request",
        lambda client, path, params: client.get(path, params=params),
    )
    actions = []

    def handler(req):
        if req.method == "POST":
            form = parse_qs(req.content.decode())
            assert form["csrf"] == ["fake"] and form["fid"] == ["42"]
            actions.append(form["act"][0])
            data = None
        elif req.url.path.endswith("seasons_series_list"):
            data = {
                "items_lists": {
                    "seasons_list": [{"meta": {"name": "示例", "season_id": 1}}]
                }
            }
        else:
            n = req.url.params["page_num"]
            data = {
                "archives": [{"title": "A", "bvid": "BV" + n}],
                "page": {"page_size": 1, "total": 2},
            }
        return httpx.Response(200, json={"code": 0, "data": data})

    transport = httpx.MockTransport(handler)
    for value in (True, False):
        assert user_space.relation(42, value, transport=transport) == value
    assert actions == ["1", "2"]
    groups = user_space.other_tab(42, 1, lambda: False, transport=transport)
    assert [v["bvid"] for v in groups[0][1]] == ["BV1", "BV2"]

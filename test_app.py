import pytest

from better_bilibili.core.bilibili_api import parse_uid
from better_bilibili.models.database import connect
from better_bilibili.ui.main_window import MainWindow
from better_bilibili.utils.config import Config
from better_bilibili.workers import parse_worker as uploader


def test_config(tmp_path):
    cfg = Config(tmp_path, tmp_path)
    cfg.save(max_concurrent=4)
    assert Config(tmp_path, tmp_path).data["max_concurrent"] == 4
    cfg.file.write_text("{")
    assert Config(tmp_path, tmp_path).data["max_concurrent"] == 2
    assert list(tmp_path.glob("*.bak"))


def test_uid():
    assert parse_uid("https://space.bilibili.com/123/upload/video?x") == 123
    with pytest.raises(ValueError):
        parse_uid("https://example.org/123")


def test_window(tmp_path, qtbot, monkeypatch):
    cfg = Config(tmp_path, tmp_path)
    db = connect(tmp_path)
    assert (
        len(db.execute("select name from sqlite_master where type='table'").fetchall())
        == 6
    )
    w = MainWindow(cfg, db)
    qtbot.addWidget(w)
    w.show()
    for i in range(12):
        w.sidebar.group.button(i).click()
    w.navigate(2)
    u = w.uploader
    monkeypatch.setattr(
        uploader,
        "fetch",
        lambda uid, page, sort, **kwargs: (
            int(uid),
            page,
            sort,
            {"name": "测试"},
            [{"title": "视频", "bvid": "BV" + str(page)}],
            31,
        ),
    )
    u.input.setText("123")
    u.search.click()
    qtbot.waitUntil(lambda: u.page == 1)
    u.all.click()
    u.next.click()
    qtbot.waitUntil(lambda: u.page == 2)
    u.all.click()
    assert u.selected == {"BV1", "BV2"}
    w.tray.hide()
    w.close()
    other = MainWindow(cfg, db)
    qtbot.addWidget(other)
    assert other.stack.currentIndex() == 2
    other.tray.hide()
    other.close()
    db.close()

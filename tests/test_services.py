import sqlite3
import time
from pathlib import Path

import httpx
from yt_dlp import YoutubeDL

from better_bilibili.core.downloader import DownloadManager
from better_bilibili.models.database import connect
from better_bilibili.utils import bilibili
from better_bilibili.utils.config import Config
from better_bilibili.workers import download_worker


def test_http(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda _: None)
    monkeypatch.setattr(bilibili, "_next", 0)
    calls = []

    def handler(request):
        calls.append(request)
        assert "referer" in request.headers
        if len(calls) == 1:
            return httpx.Response(503)
        if request.url.path.endswith("/card"):
            data = {"card": {"name": "test"}}
        elif request.url.path.endswith("/nav"):
            data = {
                "wbi_img": {"img_url": "a" * 32 + ".png", "sub_url": "b" * 32 + ".png"}
            }
        else:
            assert request.url.params["pn"] == "2"
            assert len(request.url.params["w_rid"]) == 32
            data = {
                "list": {"vlist": [{"title": "abc", "bvid": "BV1"}]},
                "page": {"count": 31},
            }
        return httpx.Response(200, json={"code": 0, "data": data})

    result = bilibili.fetch("UID: 123", 2, transport=httpx.MockTransport(handler))
    assert result[3]["mid"] == 123 and result[4][0]["bvid"] == "BV1"
    assert len(calls) == 4


def test_queue(tmp_path, qtbot, monkeypatch):
    with sqlite3.connect(tmp_path / "app.db") as old:
        old.execute(
            "CREATE TABLE Video(bvid TEXT PRIMARY KEY,uid INTEGER,title TEXT,cover TEXT,published INTEGER)"
        )
    db = connect(tmp_path)
    manager = DownloadManager(Config(tmp_path, tmp_path), db)

    def wait(worker):
        while not worker.isInterruptionRequested():
            worker.msleep(5)

    monkeypatch.setattr(download_worker.DownloadWorker, "download", wait)
    ids = [
        manager.add({"mid": 2, "name": "test"}, {"bvid": f"BV{i}", "title": "test"})
        for i in range(3)
    ]

    def status(key):
        return db.execute(
            "select status from DownloadTask where id=?", (key,)
        ).fetchone()[0]

    a, b, c = ids
    assert len(manager.active) == 2 and status(c) == "waiting"
    manager.control(a, "pause")
    qtbot.waitUntil(lambda: status(a) == "paused")
    assert status(c) == "downloading"
    manager.control(b, "cancel")
    manager.control(c, "delete")
    qtbot.waitUntil(lambda: not manager.active)
    assert (
        status(b) == "cancelled"
        and db.execute("select count(*) from DownloadTask").fetchone()[0] == 2
    )
    monkeypatch.setattr(
        download_worker.DownloadWorker,
        "download",
        lambda w: setattr(w, "error", "offline"),
    )
    manager.control(a, "resume")
    qtbot.waitUntil(lambda: status(a) == "failed")
    manager.control(a, "retry")
    assert status(a) == "downloading"
    qtbot.waitUntil(lambda: not manager.active)
    db.close()


def test_local_download(tmp_path, qtbot, monkeypatch):
    source = tmp_path / "sample.mp4"
    source.write_bytes(b"local test payload" * 5000)

    class Local(YoutubeDL):
        def extract_info(self, url, **kwargs):
            assert url.endswith("?p=2")
            assert self.cookiejar.get_cookie_header(url) == "SESSDATA=test"
            self.params["enable_file_urls"] = True
            return self.process_ie_result(
                {
                    "id": "sample",
                    "title": "sample",
                    "url": source.as_uri(),
                    "ext": "mp4",
                    "height": 720,
                    "vcodec": "h264",
                    "acodec": "aac",
                },
                download=True,
            )

    monkeypatch.setattr(download_worker, "YoutubeDL", Local)
    monkeypatch.setattr(download_worker, "find_ffmpeg", lambda path: "ffmpeg")
    db = connect(tmp_path)
    manager = DownloadManager(Config(tmp_path, tmp_path), db)
    events = []
    manager.progress.connect(lambda *args: events.append(args))
    manager.add(
        {"mid": 2, "name": "test"},
        {"bvid": "BV123", "title": "test"},
        part=2,
        cookie="SESSDATA=test",
    )
    qtbot.waitUntil(lambda: not manager.active, timeout=15000)
    state, path, error, options = db.execute(
        "select status,path,error,options from DownloadTask"
    ).fetchone()
    assert state == "completed", error
    assert events and "SESSDATA" not in options
    assert Path(path).read_bytes() == source.read_bytes()
    assert db.execute("select local_path from Video").fetchone()[0] == path
    db.close()

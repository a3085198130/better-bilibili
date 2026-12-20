import shutil
import subprocess
from pathlib import Path

import httpx
import pytest
from yt_dlp import YoutubeDL

from better_bilibili.core.downloader import DownloadManager
from better_bilibili.models.database import connect
from better_bilibili.utils import bilibili
from better_bilibili.utils.config import Config
from better_bilibili.workers import download_worker as worker


def test_backoff(monkeypatch):
    attempts = []

    def respond(req):
        attempts.append(req)
        return httpx.Response([503, 429, 412][len(attempts) - 1])

    delays = []
    monkeypatch.setattr(bilibili.time, "sleep", delays.append)
    with (
        httpx.Client(transport=httpx.MockTransport(respond)) as client,
        pytest.raises(ValueError, match="风控"),
    ):
        bilibili.request(client, "https://api.bilibili.com/x/")
    assert len(attempts) == 3 and 1 in delays and 2 in delays


def test_retry(monkeypatch):
    w = worker.DownloadWorker(1, "BV1", {})
    calls = []

    def attempt():
        calls.append(1)
        if len(calls) < 3:
            raise TimeoutError("offline")

    monkeypatch.setattr(w, "download", attempt)
    monkeypatch.setattr(w, "msleep", lambda _: None)
    w.run()
    assert len(calls) == 3 and not w.error
    assert worker.safe_name("CON", 38) == "_CON"
    assert worker.safe_name("../a:b?", 78) == "_a_b_"


@pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
    reason="需要 FFmpeg 与 FFprobe",
)
def test_dash(tmp_path, monkeypatch, qtbot):
    video = tmp_path / "video.mp4"
    audio = tmp_path / "audio.m4a"
    for src, path in [
        ("color=c=blue:s=320x240:d=1", video),
        ("sine=frequency=500:duration=1", audio),
    ]:
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", src, str(path)],
            check=True,
        )

    class Local(YoutubeDL):
        def extract_info(self, url, **kwargs):
            self.params["enable_file_urls"] = True
            return self.process_ie_result(
                {
                    "id": "dash",
                    "title": "sample",
                    "formats": [
                        {
                            "format_id": "video",
                            "url": video.as_uri(),
                            "ext": "mp4",
                            "vcodec": "h264",
                            "acodec": "none",
                            "height": 240,
                        },
                        {
                            "format_id": "audio",
                            "url": audio.as_uri(),
                            "ext": "m4a",
                            "vcodec": "none",
                            "acodec": "aac",
                        },
                    ],
                },
                download=True,
            )

    monkeypatch.setattr(worker, "YoutubeDL", Local)
    db = connect(tmp_path)
    cfg = Config(tmp_path)
    manager = DownloadManager(cfg, db)
    for quality in ("1080p", "仅音频", "720p"):
        manager.add(
            {"mid": 1, "name": "示例/作者"},
            {"title": "示例:标题", "created": 1704067200, "bvid": "BV123"},
            quality=quality,
        )
    qtbot.waitUntil(lambda: not manager.active, timeout=30000)
    rows = db.execute("SELECT path,error FROM DownloadTask ORDER BY id").fetchall()
    assert all(path for path, _ in rows), rows
    paths = [Path(p) for p, _ in rows]
    # Concurrent tasks reserve names in completion order.
    base = tmp_path / "downloads" / "示例_作者" / "2024-01-01_BV123_示例_标题.mp4"
    assert {paths[0], paths[2]} == {base, base.with_stem(base.stem + " (2)")}
    for i, path in enumerate(paths):
        streams = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type",
                "-of",
                "csv=p=0",
                str(path),
            ],
            text=True,
        )
        assert set(streams.split()) == ({"audio"} if i == 1 else {"audio", "video"})
    db.close()


def test_sidecars(tmp_path):
    stage = tmp_path / ".partial" / "test"
    stage.mkdir(parents=True)
    for ext in ("mp4", "danmaku.xml", "zh.srt", "jpg"):
        (stage / f"sample.{ext}").write_text("content")
    path = worker.publish(
        stage / "sample.mp4",
        {
            "download_dir": tmp_path,
            "part": 2,
            "author": "UP",
            "title": "标题",
            "published": 1704067200,
        },
        "BV123",
        {},
    )
    assert path.name == "2024-01-01_BV123_标题_P2.mp4"
    for suffix in (".jpg", ".zh.srt", ".danmaku.xml"):
        assert path.with_suffix(suffix).is_file()


def test_migration(tmp_path, monkeypatch):
    from better_bilibili.utils import config

    old = tmp_path / "local"
    new = tmp_path / "roaming"
    old.mkdir()
    db = connect(old)
    with db:
        db.execute("INSERT INTO Notification(message) VALUES('migrated')")
    monkeypatch.setattr(
        config.Paths,
        "writableLocation",
        lambda key: str(new if key == config.Paths.AppDataLocation else old),
    )
    cfg = Config()
    migrated = connect(cfg.root)
    assert cfg.root == new and Path(cfg.data["download_dir"]) == new / "downloads"
    assert migrated.execute("SELECT message FROM Notification").fetchone() == (
        "migrated",
    )
    migrated.close()
    db.close()

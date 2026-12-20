import json
import re
from contextlib import nullcontext
from uuid import uuid4

from PySide6.QtCore import QObject, Signal, Slot

from ..workers.download_worker import DownloadWorker


class DownloadManager(QObject):
    changed = Signal()
    progress = Signal(int, float, float, int)

    def __init__(self, cfg, db):
        super().__init__()
        self.cfg, self.db = cfg, db
        self.active = {}
        self.requests = {}
        self.cookies = {}
        self.closing = False
        with db:
            db.execute(
                "UPDATE DownloadTask SET status='paused' WHERE status IN ('downloading','waiting')"
            )

    def add(
        self,
        creator,
        video,
        *,
        part=1,
        quality=None,
        cookie="",
        cover=None,
        subtitles=None,
        danmaku=None,
        defer=False,
    ):
        cfg = self.cfg.data
        quality = quality or cfg["default_quality"]
        bv = video["bvid"]
        if (
            not re.fullmatch("BV[a-zA-Z0-9]+", bv)
            or not isinstance(part, int)
            or part < 1
            or quality not in ("720p", "1080p", "4K", "仅音频")
        ):
            raise ValueError("无效的 BV、分P或清晰度")
        options = json.dumps(
            {
                "token": uuid4().hex[:12],
                "author": creator["name"],
                "published": video.get("created"),
                "title": video["title"],
                "part": part,
                "cover": cfg.get("cover", True) if cover is None else cover,
                "subtitles": cfg.get("subtitles", False)
                if subtitles is None
                else subtitles,
                "danmaku": cfg.get("danmaku", False) if danmaku is None else danmaku,
                "download_dir": cfg["download_dir"],
                "requires_cookie": bool(cookie),
            }
        )
        # Monitor batches commit tasks, notifications and the cursor together.
        transaction = (
            nullcontext(self.db) if defer and self.db.in_transaction else self.db
        )
        with transaction as db:
            db.execute(
                "INSERT INTO Creator(uid,name,avatar,signature,followers) VALUES(?,?,?,?,?) ON CONFLICT(uid) DO UPDATE SET name=excluded.name,avatar=excluded.avatar,signature=excluded.signature,followers=excluded.followers",
                (
                    creator["mid"],
                    creator["name"],
                    creator.get("face"),
                    creator.get("sign"),
                    creator.get("fans"),
                ),
            )
            db.execute(
                "INSERT INTO Video(bvid,uid,title,cover,published) VALUES(?,?,?,?,?) ON CONFLICT(bvid) DO UPDATE SET title=excluded.title,cover=excluded.cover",
                (
                    bv,
                    creator["mid"],
                    video["title"],
                    video.get("pic"),
                    video.get("created"),
                ),
            )
            key = db.execute(
                "INSERT INTO DownloadTask(bvid,quality,options) VALUES(?,?,?)",
                (bv, quality, options),
            ).lastrowid
        if cookie:
            self.cookies[key] = cookie
        if not defer:
            self.pump()
        return key

    def pump(self):
        while not self.closing and len(self.active) < max(
            1, min(10, self.cfg.data["max_concurrent"])
        ):
            row = self.db.execute(
                "SELECT id,bvid,quality,options FROM DownloadTask WHERE status='waiting' ORDER BY id LIMIT 1"
            ).fetchone()
            if not row:
                break
            key, bv, quality, options = row
            opts = {"download_dir": self.cfg.data["download_dir"]} | json.loads(options)
            opts.update(quality=quality, ffmpeg_path=self.cfg.data["ffmpeg_path"])
            job = DownloadWorker(key, bv, opts, self.cookies.get(key, ""))
            job.progress.connect(self.progress)
            job.finished.connect(self.finish)
            self.active[key] = job
            self.status(key, "downloading")
            job.start()
        self.changed.emit()

    def status(self, key, state):
        with self.db as db:
            if state == "deleted":
                db.execute("DELETE FROM DownloadTask WHERE id=?", (key,))
            else:
                db.execute(
                    "UPDATE DownloadTask SET status=?,error='' WHERE id=?", (state, key)
                )
        if state in ("deleted", "cancelled", "completed"):
            self.cookies.pop(key, None)

    def notify(self, db, bvid, path=None):
        db.execute(
            "INSERT INTO Notification(message,uid,path) SELECT ? || title,uid,? FROM Video WHERE bvid=?",
            ("下载完成 · " if path else "下载失败 · ", path, bvid),
        )

    @Slot()
    def finish(self):
        job = self.sender()
        key = job.task_id
        self.active.pop(key)
        state = self.requests.pop(key, None)
        if state == "deleted":
            self.status(key, state)
        elif job.path:
            with self.db as db:
                db.execute(
                    "UPDATE Video SET local_path=? WHERE bvid=?", (job.path, job.bvid)
                )
                db.execute(
                    "UPDATE DownloadTask SET status='completed',progress=100,path=?,size_bytes=?,completed_at=unixepoch() WHERE id=?",
                    (job.path, job.size_bytes, key),
                )
                self.notify(db, job.bvid, job.path)
            self.cookies.pop(key, None)
        elif state:
            self.status(key, state)
        else:
            with self.db as db:
                db.execute(
                    "UPDATE DownloadTask SET status='failed',error=? WHERE id=?",
                    (job.error, key),
                )
                self.notify(db, job.bvid)
        job.deleteLater()
        self.pump()

    def control(self, key, action, cookie=""):
        row = self.db.execute(
            "SELECT status,options FROM DownloadTask WHERE id=?", (key,)
        ).fetchone()
        if not row:
            return
        status, options = row
        if action in ("retry", "resume"):
            if key in self.active or status not in ("paused", "cancelled", "failed"):
                return
            if cookie:
                self.cookies[key] = cookie
            if json.loads(options).get("requires_cookie") and not self.cookies.get(key):
                raise ValueError("请重新输入 Cookie")
            self.status(key, "waiting")
        else:
            if action != "delete" and (
                status == "completed"
                or (action == "pause" and status not in ("waiting", "downloading"))
            ):
                return
            target = {"pause": "paused", "cancel": "cancelled", "delete": "deleted"}[
                action
            ]
            if key in self.active:
                if self.requests.get(key) != "deleted":
                    self.requests[key] = target
                self.active[key].requestInterruption()
            else:
                self.status(key, target)
        self.pump()

    def shutdown(self):
        if self.closing:
            return
        self.closing = True
        for key, job in self.active.items():
            self.requests.setdefault(key, "paused")
            job.requestInterruption()
        with self.db as db:
            db.execute("UPDATE DownloadTask SET status='paused' WHERE status='waiting'")

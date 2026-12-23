import json
import sqlite3
from threading import Event
from time import time

from PySide6.QtCore import QObject, QThreadPool, QTimer, Signal, Slot

from ..workers.base import Worker
from .monitor import poll


class MonitorManager(QObject):
    """Owned by the GUI thread. Workers only fetch data, never access db or Qt widgets."""

    changed = Signal()
    notification = Signal(str)
    checked = Signal(str)

    def __init__(self, downloads):
        super().__init__()
        self.downloads = downloads
        self.db = downloads.db
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.cooldown = int(downloads.cfg.data.get("monitor_resume_at", 0))
        self.gap = downloads.cfg.data.get("author_gap", 10)
        self.resume = QTimer(self)
        self.resume.setSingleShot(True)
        self.resume.timeout.connect(self.retry_after_limit)
        if self.cooldown > time():
            self.resume.start(int((self.cooldown - time() + 1) * 1000))
        self.jobs = {}
        self.timers = {}
        self.closing = False
        self.paused = not downloads.cfg.data.get(
            "restore_monitor", True
        ) or self.db.execute(
            "SELECT value FROM AppConfig WHERE key='monitor_paused'"
        ).fetchone() == ("1",)
        self.restore()

    def restore(self):
        if not self.paused:
            for (uid,) in self.db.execute(
                "SELECT uid FROM MonitorRule WHERE enabled=1"
            ).fetchall():
                self.schedule(uid)

    def invalidate(self, uid):
        timer = self.timers.pop(uid, None)
        if timer:
            timer.stop()
            timer.timeout.disconnect(self.tick)
            timer.deleteLater()
        for current, stop in self.jobs.values():
            if current == uid:
                stop.set()

    def schedule(self, uid):
        self.invalidate(uid)
        if self.closing or self.paused:
            return
        row = self.db.execute(
            "SELECT interval_minutes FROM MonitorRule WHERE uid=? AND enabled=1", (uid,)
        ).fetchone()
        if not row:
            return
        timer = QTimer(self)
        timer.setProperty("uid", str(uid))
        timer.timeout.connect(self.tick)
        timer.start(row[0] * 60000)
        self.timers[uid] = timer
        self.check(uid, notify=False)

    @Slot()
    def tick(self):
        timer = self.sender()
        uid = int(timer.property("uid"))
        if self.timers.get(uid) is timer:
            self.check(uid)

    def save(
        self,
        uid,
        interval_minutes=15,
        quality="1080p",
        auto_download=True,
        enabled=True,
        download_latest=False,
        creator=None,
    ):
        quality = {"1080P": "1080p", "720P": "720p"}.get(quality, quality)
        if (
            not 0 < uid < 10**18
            or not 5 <= interval_minutes <= 60
            or quality not in ("4K", "1080p", "720p", "仅音频")
        ):
            raise ValueError("请检查 UID、间隔和画质")
        with self.db as db:
            db.execute(
                "INSERT OR IGNORE INTO Creator(uid,name) VALUES(?,?)", (uid, str(uid))
            )
            if creator:
                db.execute(
                    "UPDATE Creator SET name=?,avatar=? WHERE uid=?",
                    (creator["name"], creator.get("face"), uid),
                )
            name, avatar = db.execute(
                "SELECT name,avatar FROM Creator WHERE uid=?", (uid,)
            ).fetchone()
            db.execute(
                """INSERT INTO MonitorRule(uid,name,avatar,interval_minutes,quality,auto_download,enabled,download_latest)
                VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(uid) DO UPDATE SET
                interval_minutes=excluded.interval_minutes,quality=excluded.quality,
                auto_download=excluded.auto_download,enabled=excluded.enabled,
                download_latest=CASE WHEN MonitorRule.last_seen_bvid IS NULL THEN excluded.download_latest ELSE 0 END""",
                (
                    uid,
                    name or str(uid),
                    avatar,
                    interval_minutes,
                    quality,
                    auto_download,
                    enabled,
                    download_latest,
                ),
            )
        self.schedule(uid)
        self.changed.emit()

    def set_enabled(self, uid, enabled):
        with self.db as db:
            db.execute("UPDATE MonitorRule SET enabled=? WHERE uid=?", (enabled, uid))
        self.schedule(uid)
        self.changed.emit()

    def remove(self, uid):
        with self.db as db:
            db.execute("DELETE FROM MonitorRule WHERE uid=?", (uid,))
        self.invalidate(uid)
        self.changed.emit()

    def set_paused(self, paused):
        if self.paused == paused:
            return
        with self.db as db:
            db.execute(
                "INSERT OR REPLACE INTO AppConfig(key,value) VALUES('monitor_paused',?)",
                (str(int(paused)),),
            )
        self.paused = paused
        for uid in list(self.timers):
            self.invalidate(uid)
        for _, stop in self.jobs.values():
            stop.set()
        self.restore()
        self.changed.emit()

    def busy(self, uid):
        return any(
            current == uid and not stop.is_set() for current, stop in self.jobs.values()
        )

    def retry_after_limit(self):
        if not self.paused and not self.closing:
            for uid in self.timers:
                self.check(uid)

    @staticmethod
    def spaced_poll(delay, uid, anchor, stamp, stop):
        if not stop.wait(delay):
            return poll(uid, anchor, stamp, stop)
        return None

    def check(self, uid, *, notify=True):
        if self.closing or self.busy(uid) or self.cooldown > time():
            return
        row = self.db.execute(
            "SELECT last_seen_bvid,last_time FROM MonitorRule WHERE uid=?", (uid,)
        ).fetchone()
        if not row:
            return
        stop = Event()
        job = Worker(self.spaced_poll, self.gap if self.jobs else 0, uid, *row, stop)
        self.jobs[job.result] = (uid, stop)
        job.result.done.connect(self.done)
        job.result.failed.connect(self.failed)
        self.pool.start(job)
        if notify:
            self.changed.emit()

    @Slot(str)
    def failed(self, message):
        self.finish(None, message)

    @Slot(object)
    def done(self, result):
        self.finish(result, "")

    def finish(self, result, error):
        uid, stop = self.jobs.pop(self.sender())
        if stop.is_set() or self.closing:
            return
        if result and result[0].get("warning"):
            profile = result[0]
            error = profile["warning"]
            with self.db as db:
                db.execute(
                    "UPDATE MonitorRule SET name=?,avatar=? WHERE uid=?",
                    (profile["name"], profile.get("face"), uid),
                )
                db.execute(
                    "UPDATE Creator SET name=?,avatar=? WHERE uid=?",
                    (profile["name"], profile.get("face"), uid),
                )
        elif result:
            try:
                messages = self.commit(uid, *result)
            except (ValueError, KeyError, TypeError, sqlite3.Error) as exc:
                error = str(exc)
            else:
                if messages:
                    self.downloads.pump()
                    self.notification.emit(
                        messages[0]
                        if len(messages) == 1
                        else f"{result[0]['name']} 新增 {len(messages)} 条投稿"
                    )
        if any(token in error for token in ("HTTP 412", "-352", "HTTP (429)")):
            self.cooldown = int(time()) + 900
            self.resume.start(901000)
            for _, pending in self.jobs.values():
                pending.set()
            self.downloads.cfg.save(monitor_resume_at=self.cooldown)
        if error:
            with self.db as db:
                db.execute(
                    "UPDATE MonitorRule SET error=?,last_check_time=unixepoch() WHERE uid=?",
                    (error[:160], uid),
                )
        self.checked.emit(
            f"UID {uid} · " + (f"检测失败：{error[:120]}" if error else "检测完成")
        )
        self.changed.emit()

    def commit(self, uid, creator, videos):
        """Commit baseline, notifications and queue rows in one transaction."""
        messages = []
        with self.db as db:
            anchor, stamp, boundary, latest, auto, quality = db.execute(
                "SELECT last_seen_bvid,last_time,same_time_bvids,download_latest,auto_download,quality FROM MonitorRule WHERE uid=?",
                (uid,),
            ).fetchone()
            first = anchor is None
            seen = set(json.loads(boundary))
            if anchor:
                seen.add(anchor)
            ordered = sorted(videos, key=lambda v: int(v["created"]), reverse=True)
            if anchor and not stamp:
                stamp = next(
                    (int(v["created"]) for v in ordered if v["bvid"] == anchor), 0
                )
                if not stamp:
                    raise ValueError("旧基线发布时间不可用")
            fresh = [
                v
                for v in ordered
                if int(v["created"]) >= stamp and v["bvid"] not in seen
            ]
            if first:
                fresh = ordered[:1] if latest else []
            db.execute(
                "UPDATE Creator SET name=?,avatar=?,signature=?,followers=? WHERE uid=?",
                (
                    creator["name"],
                    creator.get("face"),
                    creator.get("sign"),
                    creator.get("fans"),
                    uid,
                ),
            )
            for video in reversed(fresh):
                bv = video["bvid"]
                added = db.execute(
                    """INSERT INTO Video(bvid,uid,title,cover,published,source,detected_at)
                  VALUES(?,?,?,?,?,'monitor',unixepoch()) ON CONFLICT(bvid) DO UPDATE SET
                  source='monitor',detected_at=unixepoch(),published=excluded.published
                  WHERE Video.source IS NOT 'monitor'""",
                    (bv, uid, video["title"], video.get("pic"), video["created"]),
                ).rowcount
                if not added and not first:
                    continue
                if (auto or first) and not db.execute(
                    "SELECT 1 FROM DownloadTask WHERE bvid=? AND status NOT IN ('cancelled','failed')",
                    (bv,),
                ).fetchone():
                    self.downloads.add(creator, video, quality=quality, defer=True)
                if added:
                    text = f"{creator['name']} · {video['title']} ({bv})"
                    db.execute(
                        "INSERT INTO Notification(message,uid) VALUES(?,?)", (text, uid)
                    )
                    messages.append(text)
            if ordered and int(ordered[0]["created"]) >= stamp:
                newest = int(ordered[0]["created"])
                if newest > stamp:
                    seen.clear()
                    anchor = ordered[0]["bvid"]
                elif fresh:
                    anchor = fresh[0]["bvid"]
                seen.update(v["bvid"] for v in ordered if int(v["created"]) == newest)
                stamp = newest
            db.execute(
                """UPDATE MonitorRule SET name=?,avatar=?,last_seen_bvid=?,last_time=?,same_time_bvids=?,
                       last_check_time=unixepoch(),download_latest=0,error='' WHERE uid=?""",
                (
                    creator["name"],
                    creator.get("face"),
                    anchor or "",
                    stamp,
                    json.dumps(sorted(seen)),
                    uid,
                ),
            )
        return messages

    def shutdown(self):
        self.closing = True
        for uid in list(self.timers):
            self.invalidate(uid)
        for _, stop in self.jobs.values():
            stop.set()
        self.pool.clear()

import re
from datetime import datetime, timedelta, timezone
from http.cookiejar import Cookie
from http.cookies import SimpleCookie
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

from PySide6.QtCore import QThread, Signal
from yt_dlp import YoutubeDL as BaseDL
from yt_dlp.extractor.bilibili import BiliBiliIE as BaseIE
from yt_dlp.networking.exceptions import TransportError

from ..utils.ffmpeg_utils import find_ffmpeg

_publish_lock = Lock()


class BiliBiliIE(BaseIE):
    def extract_formats(self, play_info):
        dash = play_info.get("dash") or {}
        for kind in ("audio", "video"):
            for stream in dash.get(kind) or []:
                primary = stream.get("baseUrl") or stream.get("base_url")
                mirrors = stream.get("backupUrl") or stream.get("backup_url") or []
                if primary:
                    self._downloader.mirrors[primary] = [
                        u
                        for u in mirrors
                        if u.startswith("https://")
                        and (urlsplit(u).hostname or "").endswith(
                            (".bilivideo.com", ".bilivideo.cn", ".bilibili.com")
                        )
                    ]
        return super().extract_formats(play_info)


class YoutubeDL(BaseDL):
    def __init__(self, params):
        super().__init__(params)
        self.mirrors = {}
        self.add_info_extractor(BiliBiliIE())

    def dl(self, name, info, subtitle=False, test=False):
        from .ranges import fetch_ranges

        if (
            not subtitle
            and not test
            and isinstance(name, str)
            and name != "-"
            and info.get("url") in self.mirrors
            and not info.get("fragments")
            and not Path(name + ".part").exists()
            and fetch_ranges(self, name, info)
        ):
            return True, True
        return super().dl(name, info, subtitle, test)

    def urlopen(self, req):
        try:
            return super().urlopen(req)
        except TransportError:
            for url in self.mirrors.get(getattr(req, "url", None), []):
                backup = req.copy()
                backup.update(url=url)
                backup.headers.pop("Cookie", None)
                try:
                    return super().urlopen(backup)
                except TransportError:
                    continue
            raise


def safe_name(text, limit):
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(text or ""))[:limit].strip(" .")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?", text):
        text = "_" + text
    return text or "未知"


def publish(path, opts, bvid, info):
    root = Path(opts["download_dir"]).resolve()
    author = safe_name(opts.get("author") or info.get("uploader"), 38)
    folder = (root / author).resolve()
    if folder.parent != root:
        raise ValueError("下载目录无效")
    folder.mkdir(parents=True, exist_ok=True)
    timestamp = opts.get("published") or info.get("timestamp")
    date = (
        datetime.fromtimestamp(timestamp, timezone(timedelta(hours=8))).strftime(
            "%Y-%m-%d"
        )
        if timestamp
        else safe_name(info.get("upload_date") or "未知日期", 10)
    )
    title = safe_name(opts.get("title") or info.get("title"), 78)
    part = opts["part"]
    base = f"{date}_{bvid}_{title}" + (f"_P{part}" if part > 1 else "")
    # Each task owns a staging directory. Move the media last.
    files = [
        f
        for f in path.parent.iterdir()
        if f.is_file()
        and f != path
        and f.name.startswith(path.stem + ".")
        and not f.name.endswith((".part", ".ytdl", ".temp"))
    ]
    files.append(path)
    with _publish_lock:
        index = 1
        while True:
            stem = base if index == 1 else f"{base} ({index})"
            targets = [folder / (stem + f.name[len(path.stem) :]) for f in files]
            if not any(t.exists() for t in targets):
                break
            index += 1
        moved = []
        try:
            for source, target in zip(files, targets, strict=True):
                source.rename(target)
                moved.append((source, target))
        except OSError:
            for source, target in reversed(moved):
                target.rename(source)
            raise
    return targets[-1]


def summary(exc):
    msg = str(exc)
    if "UNEXPECTED_EOF" in msg or "Connection reset" in msg:
        return "媒体连接中断，请检查网络或代理后重试"
    if "Requested format is not available" in msg:
        return "当前清晰度不可用，请尝试其他画质"
    if "Postprocessing:" in msg:
        return "FFmpeg 处理失败，请检查安装路径和磁盘空间"
    if "412" in msg or "-352" in msg:
        return "B站风控限制，请稍后重试"
    if any(
        x in msg.lower()
        for x in (
            "403",
            "401",
            "-101",
            "login",
            "log in",
            "premium",
            "会员",
            "登录",
            "cookie",
        )
    ):
        return "登录失效或权限不足，请重新登录并确认视频访问权限"
    if isinstance(exc, OSError) and exc.errno in (13, 28):
        return "目录不可写或磁盘空间不足"
    msg = re.sub(r"https?://\S+", "[链接]", msg)
    msg = re.sub(r"(?i)(cookie|sessdata|bili_jct|dedeuserid)\s*[:=].*", "[已隐藏]", msg)
    return " ".join(msg.split())[:180] or type(exc).__name__


class DownloadWorker(QThread):
    progress = Signal(int, float, float, int)

    def __init__(self, task_id, bvid, options, cookie=""):
        super().__init__()
        self.task_id = task_id
        self.bvid = bvid
        self.options = options
        self.cookie = cookie
        self.path = None
        self.size_bytes = 0
        self.error = ""
        self.last = -1.0

    def hook(self, data):
        if self.isInterruptionRequested():
            raise InterruptedError
        now = monotonic()
        if now - self.last < 0.15 and data["status"] == "downloading":
            return
        self.last = now
        size = data.get("total_bytes") or data.get("total_bytes_estimate")
        percent = (
            min(99.0, 100 * (data.get("downloaded_bytes") or 0) / size) if size else 0.0
        )
        eta = data.get("eta")
        self.progress.emit(
            self.task_id,
            percent,
            float(data.get("speed") or 0),
            int(eta) if eta is not None else -1,
        )

    def run(self):
        try:
            for attempt in range(3):
                if self.isInterruptionRequested():
                    return
                try:
                    self.download()
                    return
                except Exception as exc:  # noqa: BLE001
                    reason = summary(exc)
                    if self.isInterruptionRequested():
                        return
                    if (
                        attempt == 2
                        or isinstance(exc, (ValueError, PermissionError))
                        or any(t in reason for t in ("风控", "权限", "空间不足"))
                    ):
                        self.error = (
                            reason
                            if not self.cookie
                            or reason.startswith(
                                ("媒体连接", "当前清晰度", "FFmpeg 处理", "目录不可写")
                            )
                            or "权限" in reason
                            or "风控" in reason
                            else f"{type(exc).__name__}，请检查网络或 FFmpeg"
                        )
                        return
                    for _ in range(10 * 2**attempt):
                        if self.isInterruptionRequested():
                            return
                        self.msleep(100)
        finally:
            self.cookie = ""

    def download(self):
        opts = self.options
        ff = find_ffmpeg(opts["ffmpeg_path"])
        if not ff:
            self.error = "未找到 FFmpeg，请在设置中指定路径"
            return
        quality = opts["quality"]
        height = {"4K": 2160, "1080p": 1080, "720p": 720}.get(quality)
        fmt = f"bv[height<={height}]+ba/b[height<={height}]" if height else "ba"
        part = opts["part"]
        folder = (
            Path(opts["download_dir"]).resolve()
            / ".partial"
            / str(opts.get("token", self.task_id))
        )
        paths = []
        token = opts.get("token", self.task_id)
        params = {
            "format": fmt,
            "ffmpeg_location": ff,
            "merge_output_format": "mp4",
            "postprocessors": [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}]
            if height
            else [],
            "outtmpl": str(folder).replace("%", "%%")
            + f"/{self.bvid}_P{part}_{quality}_{token}.%(ext)s",
            "noplaylist": True,
            "continuedl": True,
            "writethumbnail": opts["cover"],
            "writesubtitles": opts["subtitles"] or opts.get("danmaku", False),
            "subtitleslangs": (["all"] if opts["subtitles"] else ["danmaku"])
            if opts.get("danmaku")
            else ["all", "-danmaku"],
            "socket_timeout": 12,
            "retries": 2,
            "quiet": True,
            "noprogress": True,
            "no_warnings": True,
            "progress_hooks": [self.hook],
            "post_hooks": [paths.append],
        }
        with YoutubeDL(params) as ydl:
            if self.cookie:
                cookies = SimpleCookie(self.cookie)
                if not cookies:
                    raise ValueError("Cookie 格式错误")
                for name, item in cookies.items():
                    ydl.cookiejar.set_cookie(
                        Cookie(
                            0,
                            name,
                            item.value,
                            None,
                            False,
                            ".bilibili.com",
                            True,
                            True,
                            "/",
                            True,
                            True,
                            None,
                            True,
                            None,
                            None,
                            {},
                        )
                    )
            if self.isInterruptionRequested():
                return
            info = ydl.extract_info(
                f"https://www.bilibili.com/video/{self.bvid}?p={part}", download=True
            )
            path = Path(paths[-1] if paths else info["filepath"])
            if not path.is_file():
                raise FileNotFoundError("未找到下载后的媒体文件")
            self.size_bytes = path.stat().st_size
            self.path = str(publish(path, opts, self.bvid, info))

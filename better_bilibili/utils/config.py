import json
import shutil
import sqlite3
import time
from pathlib import Path

from PySide6.QtCore import QStandardPaths as Paths


def app_root():
    root = Path(Paths.writableLocation(Paths.AppDataLocation))
    old = Path(Paths.writableLocation(Paths.AppLocalDataLocation))
    if not root.is_absolute():
        raise OSError("无法定位用户应用数据目录")
    root.mkdir(parents=True, exist_ok=True)
    if old != root and not (root / "app.db").exists():
        for name in ("config.json", "window.ini"):
            if (old / name).is_file() and not (root / name).exists():
                shutil.copyfile(old / name, root / name)
        if (old / "app.db").is_file():
            temp = root / "migration.tmp"
            source = sqlite3.connect((old / "app.db").as_uri() + "?mode=ro", uri=True)
            target = sqlite3.connect(temp)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
            temp.replace(root / "app.db")
    return root


class Config:
    def __init__(self, root=None, downloads=None):
        self.root = Path(root or app_root())
        self.root.mkdir(parents=True, exist_ok=True)
        self.file = self.root / "config.json"
        self.data = {
            "download_dir": str(
                Path(downloads) / "Better-Bilibili"
                if downloads
                else self.root / "downloads"
            ),
            "max_concurrent": 2,
            "restore_monitor": True,
            "cover": True,
            "subtitles": False,
            "danmaku": False,
            "default_quality": "1080p",
            "monitor_interval": 15,
            "ffmpeg_path": "",
        }
        if self.file.exists():
            try:
                raw = json.loads(self.file.read_text(encoding="utf8"))
                if (
                    not isinstance(raw, dict)
                    or any(
                        type(raw.get(k, v)) is not type(v) for k, v in self.data.items()
                    )
                    or not raw.get("download_dir", "default").strip()
                ):
                    raise ValueError
                self.data.update(raw)
            except ValueError:
                self.file.rename(self.file.with_suffix(f".{time.time_ns()}.bak"))
        self.save()

    def save(self, **changes):
        data = self.data | changes
        Path(data["download_dir"]).mkdir(parents=True, exist_ok=True)
        temp = self.file.with_suffix(".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
        temp.replace(self.file)
        self.data = data

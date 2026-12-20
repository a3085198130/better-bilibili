import shutil
import sys
from pathlib import Path


def find_ffmpeg(path=""):
    if path:
        p = Path(path).expanduser()
        if p.is_dir():
            p = p / "ffmpeg"
        if p.name.lower() not in ("ffmpeg", "ffmpeg.exe"):
            return None
        return shutil.which(str(p.resolve()))
    if getattr(sys, "frozen", False):
        for base in (Path(sys.executable).parent, Path(sys._MEIPASS)):
            for folder in (base / "bin", base):
                found = shutil.which(str(folder / "ffmpeg.exe"))
                if found:
                    return found
    return shutil.which("ffmpeg")

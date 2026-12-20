import sys
from pathlib import Path


def resource(name):
    base = (
        Path(sys._MEIPASS) / "better_bilibili"
        if hasattr(sys, "_MEIPASS")
        else Path(__file__).resolve().parents[1]
    )
    return base / "ui" / name

import os
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont, QFontDatabase, QIcon
from PySide6.QtWidgets import QApplication

from .models.database import connect
from .ui.main_window import MainWindow
from .utils.config import Config
from .utils.resources import resource


def configure_font(app):
    if os.name == "nt" and "Microsoft YaHei UI" not in QFontDatabase.families():
        directory = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        for filename in ("msyh.ttc", "msyhbd.ttc"):
            QFontDatabase.addApplicationFont(str(directory / filename))
    for family in ("Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC"):
        if family in QFontDatabase.families():
            app.setFont(QFont(family))
            break


def run():
    if os.name == "nt":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "BetterBilibili.Desktop"
        )
        for stream in ("stdout", "stderr"):
            if getattr(sys, stream) is None:
                setattr(sys, stream, open(os.devnull, "w", encoding="utf8"))  # noqa: SIM115 - process lifetime
    app = QApplication([])
    app.setStyle("Fusion")
    configure_font(app)
    app.setApplicationName("Better-Bilibili")
    app.setWindowIcon(QIcon(str(resource("app.ico"))))
    smoke = "--self-test" in sys.argv
    if smoke:
        app.setApplicationName("Better-Bilibili-SelfTest")
    cfg = Config()
    db = connect(cfg.root)
    window = MainWindow(cfg, db)
    if "--native" not in sys.argv:
        from .ui.web import INDEX, Desktop

        if INDEX.exists():
            window.desktop = Desktop(window)
    window.setWindowIcon(app.windowIcon())
    window.show()
    if os.name == "nt" and app.platformName() == "windows":
        # Supply both taskbar and small caption icons on the actual top-level HWND.
        from ctypes import wintypes

        user = ctypes.windll.user32
        load = user.LoadImageW
        load.restype = wintypes.HANDLE
        load.argtypes = [
            wintypes.HANDLE,
            wintypes.LPCWSTR,
            wintypes.UINT,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        ]
        hwnd = wintypes.HWND(int(window.winId()))
        for kind, metric in ((0, 49), (1, 11)):
            size = user.GetSystemMetrics(metric)
            handle = load(None, str(resource("app.ico")), 1, size, size, 0x10)
            if handle:
                user.SendMessageW(hwnd, 0x80, kind, wintypes.HANDLE(handle))
                app.aboutToQuit.connect(
                    lambda h=handle: user.DestroyIcon(wintypes.HANDLE(h))
                )
    if smoke:
        from keyring import get_keyring
        from yt_dlp import YoutubeDL

        from .utils.ffmpeg_utils import find_ffmpeg

        with YoutubeDL({"quiet": True, "cachedir": False}) as engine:
            engine.get_info_extractor("BiliBili")
        if app.windowIcon().isNull() or window.stack.count() != 12:
            raise RuntimeError("应用资源不完整")
        window.floating.write(
            f"自检通过 · yt-dlp BiliBili · {get_keyring().__class__.__module__} · FFmpeg {find_ffmpeg() or '未找到'}"
        )
        if hasattr(window, "desktop"):

            def rendered(ok):
                if ok:
                    window.floating.write("React UI loaded")
                    window.exit_app()
                else:
                    app.exit(2)

            def verify_ui():
                window.desktop.view.page().runJavaScript(
                    "document.querySelectorAll('nav button').length===12", rendered
                )

            QTimer.singleShot(5000, verify_ui)
        else:
            QTimer.singleShot(200, window.exit_app)
    else:
        window.verify_account()
    try:
        return app.exec()
    finally:
        db.close()

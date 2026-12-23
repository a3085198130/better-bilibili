# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules,copy_metadata

root=Path(SPECPATH)
icon=str(root/"better_bilibili/ui/app.ico")
bins=[]
if os.getenv("BB_FFMPEG_DIR"):
    bins=[(str(Path(os.environ["BB_FFMPEG_DIR"])/name),"bin") for name in ("ffmpeg.exe","ffprobe.exe")]
data=[("better_bilibili/ui/chevron.svg","better_bilibili/ui"),(icon,"better_bilibili/ui"),("better_bilibili/ui/main.qss","better_bilibili/ui")]+copy_metadata("keyring")+copy_metadata("yt-dlp")
hidden=collect_submodules("yt_dlp")+["keyring.backends.Windows","win32ctypes.pywin32.win32cred","win32ctypes.pywin32.pywintypes","PySide6.QtSvg"]
if (root/"frontend/dist/index.html").exists():
    data += [("frontend/dist","frontend/dist"),("frontend/shell.html","frontend"),("frontend/LICENSE","frontend")]
a=Analysis(["better_bilibili/main.py"],pathex=[str(root)],binaries=bins,datas=data,hiddenimports=hidden,excludes=["pytest","tkinter"])
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name="Better-Bilibili",icon=icon,console=False,upx=False)
coll=COLLECT(exe,a.binaries,a.datas,upx=False,name="Better-Bilibili")

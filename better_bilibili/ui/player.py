from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
)

from ..core.personal import cookie_value
from ..workers.download_worker import DownloadWorker


def clock(ms):
    s = ms // 1000
    return f"{s // 60:02}:{s % 60:02}"


class Player(QDialog):
    def __init__(self, window, title):
        super().__init__(window, Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowModality(Qt.WindowModal)
        self.setGeometry(window.geometry())
        self.setWindowTitle(title)
        self.setStyleSheet("""
        QDialog,QLabel,QVideoWidget {background:#101115;color:white;font-size:14px}
        QPushButton {border:none;background:#242529;color:white;padding:6px 12px;border-radius:14px}
        QPushButton:hover {background:#494950}
        QSlider::groove:horizontal {height:4px;background:#444}
        QSlider::sub-page:horizontal {background:#ff2c55}
        QSlider::handle:horizontal {background:white;width:12px;margin:-4px 0;border-radius:6px}
        """)
        self.worker = None
        self.temp = None
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        layout.addLayout(top)

        def button(row, text, callback):
            btn = QPushButton(text)
            btn.setAutoDefault(False)
            btn.clicked.connect(callback)
            row.addWidget(btn)
            return btn

        button(top, "×", self.close).setFixedSize(38, 38)
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        top.addWidget(self.status, 1)
        self.video = QVideoWidget()
        layout.addWidget(self.video, 1)
        self.media = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.media.setAudioOutput(self.audio)
        self.media.setVideoOutput(self.video)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.play = button(controls, "播放", self.toggle)
        self.time = QLabel("00:00")
        controls.addWidget(self.time)
        controls.addStretch()
        button(
            controls,
            "静音 / 恢复",
            lambda: self.audio.setMuted(not self.audio.isMuted()),
        )
        volume = QSlider(Qt.Horizontal)
        volume.setRange(0, 100)
        volume.setValue(80)
        self.audio.setVolume(0.8)
        volume.setFixedWidth(90)
        volume.valueChanged.connect(lambda v: self.audio.setVolume(v / 100))
        controls.addWidget(volume)
        self.rate = button(controls, "1×", self.speed)
        button(controls, "全屏", self.full)
        self.seek = QSlider(Qt.Horizontal)
        layout.addWidget(self.seek)
        caption = QLabel()
        caption.setTextFormat(Qt.PlainText)
        caption.setText(title)
        caption.setWordWrap(True)
        layout.addWidget(caption)
        self.seek.sliderMoved.connect(self.media.setPosition)
        self.media.durationChanged.connect(lambda n: self.seek.setRange(0, n))
        self.media.positionChanged.connect(self.position)
        self.media.playbackStateChanged.connect(
            lambda _: self.play.setText("暂停" if self.media.isPlaying() else "播放")
        )
        self.media.errorOccurred.connect(
            lambda *_: self.status.setText("播放失败，请检查文件或编码格式")
        )
        QShortcut("Space", self, activated=self.toggle)
        QShortcut("F", self, activated=self.full)

    def position(self, n):
        if not self.seek.isSliderDown():
            self.seek.setValue(n)
        self.time.setText(clock(n) + " / " + clock(self.media.duration()))

    def toggle(self):
        self.media.pause() if self.media.isPlaying() else self.media.play()

    def speed(self):
        rate = self.media.playbackRate() + 0.25
        rate = rate if rate <= 2 else 0.75
        self.media.setPlaybackRate(rate)
        self.rate.setText(f"{rate:g}×")

    def full(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def local(self, path):
        self.status.clear()
        self.media.setSource(QUrl.fromLocalFile(str(path)))
        self.media.play()

    def preview(self, bv, window):
        self.status.setText("正在准备 720p 预览…")
        self.temp = TemporaryDirectory(ignore_cleanup_errors=True)
        opts = {
            "download_dir": self.temp.name,
            "ffmpeg_path": window.cfg.data["ffmpeg_path"],
            "quality": "720p",
            "part": 1,
            "cover": False,
            "subtitles": False,
        }
        self.worker = DownloadWorker(
            0, bv, opts, cookie_value() if window.account else ""
        )
        self.worker.progress.connect(self.progress)
        self.worker.finished.connect(self.ready)
        self.worker.start()

    def progress(self, _, percent, speed, eta):
        self.status.setText(
            f"正在缓存预览   {percent:.0f}%   {speed / 1048576:.1f} MB/s"
        )

    def ready(self):
        job = self.worker
        self.worker = None
        if self.isHidden():
            self.cleanup()
            self.deleteLater()
        elif job.path:
            self.local(job.path)
        else:
            self.status.setText(job.error or "预览失败")

    def cleanup(self):
        if self.temp:
            self.temp.cleanup()
            self.temp = None
        self.parent().players.discard(self)

    def done(self, result):
        self.media.stop()
        self.media.setSource(QUrl())
        if self.worker:
            self.setAttribute(Qt.WA_DeleteOnClose, False)
            self.worker.requestInterruption()
        else:
            self.cleanup()
        super().done(result)


def show_player(window, title, path=None, bv=None):
    if not hasattr(window, "players"):
        window.players = set()
    if bv:
        row = window.manager.db.execute(
            """SELECT path FROM DownloadTask WHERE bvid=? AND status='completed'
        AND COALESCE(json_extract(options,'$.part'),1)=1 AND quality IN ('720p','1080p','4K') ORDER BY id DESC LIMIT 1""",
            (bv,),
        ).fetchone()
        if row and row[0] and Path(row[0]).is_file():
            path = row[0]
    player = Player(window, title)
    window.players.add(player)
    player.show()
    if path:
        player.local(path)
    else:
        player.preview(bv, window)

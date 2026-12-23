import shutil
import subprocess
from io import BytesIO
from threading import Barrier

import pytest
from PySide6.QtWidgets import QWidget

from better_bilibili.ui.player import show_player
from better_bilibili.workers.ranges import CHUNK, fetch_ranges


def test_concurrent_ranges(tmp_path):
    source = bytes(range(251)) * 68000
    barrier = Barrier(3, timeout=5)

    class Engine:
        def __init__(self):
            self.params = {}

        def urlopen(self, req):
            a, b = map(int, req.headers["Range"][6:].split("-"))
            b = min(b, len(source) - 1)
            if CHUNK <= a <= 3 * CHUNK:
                barrier.wait()
            response = BytesIO(source[a : b + 1])
            response.status = 206
            response.headers = {"Content-Range": f"bytes {a}-{b}/{len(source)}"}
            return response

    target = tmp_path / "test.mp4"
    assert fetch_ranges(Engine(), str(target), {"url": "https://example.org/video"})
    assert target.read_bytes() == source


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg required")
def test_local_player(tmp_path, qtbot):
    video = tmp_path / "sample.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=red:size=320x240:duration=3",
            "-c:v",
            "mpeg4",
            str(video),
        ],
        check=True,
    )
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.resize(900, 600)
    parent.show()
    show_player(parent, "sample", path=video)
    player = next(iter(parent.players))
    assert player.size() == parent.size()
    qtbot.waitUntil(lambda: player.media.position() > 0, timeout=12000)
    player.toggle()
    player.speed()
    assert player.media.playbackRate() == 1.25
    player.close()
    qtbot.waitUntil(lambda: not parent.players)
    assert video.exists()

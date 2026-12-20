from pathlib import Path
from struct import pack

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


def build():
    svg = QSvgRenderer(b"""<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256">
    <rect width="256" height="256" rx="64" fill="#ff2c55"/>
    <g stroke="white" stroke-width="16" stroke-linecap="round" fill="none">
    <path d="M92 51L119 79 M164 51L137 79"/>
    <rect x="43" y="80" width="170" height="119" rx="30"/>
    <path d="M90 125v26 M166 125v26"/></g></svg>""")
    sizes = (16, 24, 32, 48, 64, 128, 256)
    header = pack("<HHH", 0, 1, len(sizes))
    data = b""
    for size in sizes:
        image = QImage(size, size, QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        svg.render(painter)
        painter.end()
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        assert image.save(buffer, "PNG")
        raw = bytes(buffer.data())
        header += pack(
            "<BBBBHHII",
            size % 256,
            size % 256,
            0,
            0,
            1,
            32,
            len(raw),
            6 + 16 * len(sizes) + len(data),
        )
        data += raw
    root = Path(__file__).resolve().parents[1]
    (root / "better_bilibili/ui/app.ico").write_bytes(header + data)


if __name__ == "__main__":
    build()

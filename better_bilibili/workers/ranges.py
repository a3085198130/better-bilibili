"""Bounded byte-range downloads for Bilibili DASH tracks."""

import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Lock
from time import monotonic

from yt_dlp.networking import Request

CHUNK = 4 * 1024 * 1024


def fetch_ranges(engine, name, info):
    dest = Path(name)
    if dest.exists() or Path(name + ".part").exists():
        return False
    headers = dict(info.get("http_headers") or {})
    headers["Accept-Encoding"] = "identity"
    stop = Event()
    lock = Lock()
    started = monotonic()
    done = 0
    stage = Path(name + ".ranges")
    size = 0

    def read(start, end):
        nonlocal done, size
        if stop.is_set():
            return
        request = Request(
            info["url"], headers={**headers, "Range": f"bytes={start}-{end}"}
        )
        with engine.urlopen(request) as response:
            match = re.fullmatch(
                r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", "")
            )
            if response.status != 206 or not match:
                raise ValueError("Range unsupported")
            a, b, total = map(int, match.groups())
            if a != start or b != min(end, total - 1) or (size and size != total):
                raise ValueError("Invalid range")
            if not start:
                size = total
            with stage.open("r+b") as out:
                out.seek(start)
                left = b - start + 1
                while left and not stop.is_set():
                    block = response.read(min(128 * 1024, left))
                    if not block:
                        raise OSError("Incomplete range")
                    out.write(block)
                    left -= len(block)
                    with lock:
                        done += len(block)
                        speed = done / max(0.001, monotonic() - started)
                        for hook in engine.params.get("progress_hooks", []):
                            hook(
                                {
                                    "status": "downloading",
                                    "downloaded_bytes": done,
                                    "total_bytes": size,
                                    "speed": speed,
                                    "eta": (size - done) / speed,
                                }
                            )

    def part(start):
        try:
            read(start, start + CHUNK - 1)
        except Exception:
            stop.set()
            raise

    try:
        stage.touch()
        part(0)
        with ThreadPoolExecutor(max_workers=3) as pool:
            for _ in pool.map(part, range(CHUNK, size, CHUNK)):
                pass
        if done != size or stage.stat().st_size != size:
            return False
        stage.replace(dest)
        return True
    except InterruptedError:
        raise
    except Exception:  # noqa: BLE001
        # Standard yt-dlp handles unsupported ranges, retries and resume.
        return False
    finally:
        stage.unlink(missing_ok=True)

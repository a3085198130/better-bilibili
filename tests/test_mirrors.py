from yt_dlp.networking import Request
from yt_dlp.networking.exceptions import TransportError

from better_bilibili.workers.download_worker import BaseDL, BaseIE, YoutubeDL, summary


def test_backup_range(monkeypatch):
    primary = "https://a.bilivideo.com/video"
    mirror = "https://b.bilivideo.com/video"
    monkeypatch.setattr(BaseIE, "extract_formats", lambda *_: [])
    with YoutubeDL({"quiet": True}) as dl:
        ie = dl.get_info_extractor("BiliBili")
        ie.extract_formats(
            {
                "dash": {
                    "video": [
                        {
                            "baseUrl": primary,
                            "backupUrl": ["https://untrusted.invalid/video", mirror],
                        }
                    ]
                }
            }
        )

        def fetch(self, request):
            if request.url == primary:
                raise TransportError("UNEXPECTED_EOF")
            assert request.url == mirror
            assert request.headers["Range"] == "bytes=99-"
            assert "Cookie" not in request.headers
            return True

        monkeypatch.setattr(BaseDL, "urlopen", fetch)
        req = Request(primary, headers={"Range": "bytes=99-", "Cookie": "test=1"})
        assert dl.urlopen(req)
        assert req.url == primary


def test_connection_error():
    assert "媒体连接中断" in summary(TransportError("UNEXPECTED_EOF_WHILE_READING"))

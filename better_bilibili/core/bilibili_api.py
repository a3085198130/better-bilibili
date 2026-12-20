import httpx

from ..utils.bilibili import fetch, parse_uid

__all__ = ["fetch", "image_bytes", "parse_uid"]


def image_bytes(url):
    url = (
        "https:" + url
        if url.startswith("//")
        else url.replace("http://", "https://", 1)
    )
    if not httpx.URL(url).host.endswith(".hdslb.com"):
        return b""
    return httpx.get(url + "@360w.webp", timeout=6).raise_for_status().content

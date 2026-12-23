from ..utils.bilibili import fetch as fetch_space
from .personal import cookie_value


def fetch(uid, page, order):
    return fetch_space(
        uid, page, order, profile_only_on_error=True, cookie=cookie_value()
    )


def poll(uid, anchor, stamp, stop):
    """Fetch newest-first, retaining the entire boundary second for deduplication."""
    videos = {}
    page = 1
    while not stop.is_set():
        _, _, _, creator, items, total = fetch(uid, page, "pubdate")
        if creator.get("warning"):
            return creator, []
        if not items and total:
            raise ValueError("投稿列表不完整")
        if any(
            not item.get("bvid") or int(item.get("created") or 0) <= 0 for item in items
        ):
            raise ValueError("投稿缺少 BV 号或发布时间，未更新基线")
        before = len(videos)
        for item in items:
            if anchor and not stamp and item["bvid"] == anchor:
                return creator, list(videos.values()) + [item]
            videos.setdefault(item["bvid"], item)
        # An old pinned item must not hide newer videos below it.
        cutoff = (
            stamp
            if anchor is not None
            else max((int(v["created"]) for v in videos.values()), default=0)
        )
        if page * 30 >= total or (items and int(items[-1]["created"]) < cutoff):
            break
        if len(videos) == before or page >= 100:
            raise ValueError("分页未能到达上次检测位置，保留原基线")
        page += 1
    if stop.is_set():
        return None
    if anchor and not stamp and anchor not in videos:
        raise ValueError("旧版监控基线已不可见，请重新添加规则")
    return creator, list(videos.values())

import httpx
import keyring

from ..utils.bilibili import HEADERS, request

SERVICE = "Better-Bilibili"
ACCOUNT = "bilibili.com"


def cookie_value():
    try:
        return keyring.get_password(SERVICE, ACCOUNT) or ""
    except Exception:  # noqa: BLE001
        raise ValueError("无法读取系统凭据库") from None


def save_cookie(value):
    if value and (not value.isascii() or not value.isprintable() or "=" not in value):
        raise ValueError("请输入单行 Cookie 键值对")
    try:
        if value:
            keyring.set_password(SERVICE, ACCOUNT, value)
        elif cookie_value():
            keyring.delete_password(SERVICE, ACCOUNT)
    except Exception:  # noqa: BLE001
        raise ValueError("凭据库写入失败，请检查系统授权和 Cookie 长度") from None


def liked_videos(data):
    """Normalize current data.list and legacy data arrays before local paging."""
    if isinstance(data, dict):
        if "list" not in data:
            raise ValueError("点赞列表格式已变化，未找到视频列表")
        data = data["list"]
    if data is None:
        return []
    if not isinstance(data, list):
        raise ValueError("点赞列表格式异常，请刷新后重试")  # noqa: TRY004 - invalid API payload
    return [item for item in data if isinstance(item, dict) and item.get("bvid")]


def library(kind, page, folder=None, cancel=None, *, transport=None):
    def guard(_):
        if cancel and cancel.is_set():
            raise InterruptedError("账号已切换")

    guard(None)
    cookie = cookie_value()
    if not cookie:
        raise ValueError("请先在设置中保存 Cookie")
    with httpx.Client(
        base_url="https://api.bilibili.com/x/",
        headers=HEADERS | {"Cookie": cookie},
        timeout=10,
        transport=transport,
        event_hooks={"request": [guard]},
    ) as client:

        def api(path, **params):
            payload = request(client, path, params).json()
            if payload["code"]:
                raise ValueError(
                    f"访问失败（{payload['code']}），请检查 Cookie 或账号权限"
                )
            return payload["data"]

        user = api("web-interface/nav")
        if not user.get("isLogin"):
            raise ValueError("Cookie 已失效，请重新登录")
        mid = user["mid"]
        folders = []
        cards = []
        if kind == "likes":
            items = liked_videos(api("space/like/video", vmid=mid))
            total = len(items)
            items = items[(page - 1) * 20 : page * 20]
        else:
            pn = 1
            seen = set()
            while True:
                data = api("v3/fav/folder/created/list", up_mid=mid, pn=pn, ps=20)
                if "list" not in data:
                    data = api("v3/fav/folder/created/list-all", up_mid=mid)
                batch = data.get("list") or []
                before = len(seen)
                for f in batch:
                    if f["id"] in seen:
                        continue
                    seen.add(f["id"])
                    folders.append((f["id"], f["title"]))
                    cards.append(
                        {
                            "name": f["title"],
                            "cover": f.get("cover"),
                            "count": f.get("media_count"),
                        }
                    )
                if len(seen) == before or not data.get(
                    "has_more",
                    len(batch) == 20 and len(seen) < data.get("count", len(seen)),
                ):
                    break
                pn += 1
            if folders:
                if folder not in dict(folders):
                    folder = folders[0][0]
                result = api(
                    "v3/fav/resource/list",
                    media_id=folder,
                    pn=page,
                    ps=20,
                    order="mtime",
                    platform="web",
                )
                items = result.get("medias") or []
                total = result["info"]["media_count"]
            else:
                items, total = [], 0
        videos = []
        for v in items:
            author = v.get("owner") or v.get("upper") or {}
            if not v.get("bvid") or not author.get("mid") or v.get("type", 2) != 2:
                continue
            videos.append(
                {
                    "bvid": v["bvid"],
                    "title": v["title"],
                    "pic": v.get("pic") or v.get("cover"),
                    "created": v.get("pubdate") or v.get("pubtime"),
                    "duration": v.get("duration"),
                    "creator": author,
                }
            )
        return (
            (mid, folder),
            page,
            folder,
            {
                "name": user["uname"],
                "face": user.get("face"),
                "folders": folders,
                "cards": cards,
            },
            videos,
            total,
        )

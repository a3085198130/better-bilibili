import html
import re

import httpx

from ..utils.bilibili import HEADERS, request, sign
from .personal import cookie_value
from .user_space import checked, video_row


def clean(text):
    return html.unescape(re.sub("<[^>]+>", "", text or ""))


def browse(mode, keyword, page, *, transport=None):
    headers = HEADERS.copy()
    if mode == "following":
        secret = cookie_value()
        if not secret:
            raise ValueError("请先登录 B站账号")
        headers["Cookie"] = secret
    with httpx.Client(
        base_url="https://api.bilibili.com/x/",
        headers=headers,
        timeout=10,
        transport=transport,
    ) as client:
        if mode == "following":
            data = checked(
                request(
                    client,
                    "relation/followings",
                    {"vmid": keyword, "pn": page, "ps": 50},
                )
            )
            return data.get("list") or [], data["total"] > 50 * page
        if mode == "popular":
            data = checked(
                request(client, "web-interface/popular", {"pn": page, "ps": 20})
            )
            items = data.get("list") or []
            more = bool(items) and not data.get("no_more")
        else:
            nav = request(client, "web-interface/nav").json()
            if nav["code"] not in (0, -101):
                raise ValueError(str(nav["code"]))
            params = sign(
                {"keyword": keyword, "search_type": mode, "page": page},
                nav["data"]["wbi_img"],
            )
            data = checked(request(client, "web-interface/wbi/search/type", params))
            items = data.get("result") or []
            more = page < int(data.get("numPages") or 0)
            if mode == "bili_user":
                return [
                    {
                        "mid": int(i["mid"]),
                        "name": clean(i["uname"]),
                        "face": i.get("upic"),
                        "fans": i.get("fans", "—"),
                        "videos": i.get("videos", "—"),
                    }
                    for i in items
                ], more
        videos = []
        for item in items:
            if not re.fullmatch("BV[a-zA-Z0-9]+", item.get("bvid") or ""):
                continue
            video = video_row(item)
            video["title"] = clean(video["title"])
            if "creator" not in video:
                video["creator"] = {
                    "mid": int(item["mid"]),
                    "name": clean(item["author"]),
                }
            videos.append(video)
        return videos, more


def rooms(uids, room_id=None, *, transport=None):
    with httpx.Client(
        base_url="https://api.live.bilibili.com/room/v1/Room/",
        headers=HEADERS,
        timeout=9,
        transport=transport,
    ) as client:
        if room_id:
            uids = [checked(request(client, "room_init", {"id": room_id}))["uid"]]
        result = {}
        for start in range(0, len(uids), 40):
            records = (
                checked(
                    request(
                        client,
                        "get_status_info_by_uids",
                        {"uids[]": uids[start : start + 40]},
                    )
                )
                or {}
            )
            for uid, item in records.items():
                if item.get("room_id"):
                    result[str(uid)] = {
                        "room": int(item["room_id"]),
                        "name": item["uname"],
                        "title": item["title"],
                        "status": int(item["live_status"]),
                        "online": item.get("online", "—"),
                    }
        if not result:
            raise ValueError("未找到直播间，请核对房间号或 UID")
        return result

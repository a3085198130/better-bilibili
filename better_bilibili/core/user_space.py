from http.cookies import SimpleCookie

import httpx

from ..utils.bilibili import HEADERS, request
from .personal import cookie_value, liked_videos


def explain(message):
    if "-40301" in message:
        return "该用户未公开此列表，当前账号无权查看。"
    if any(code in message for code in ("412", "429", "-352", "-403", "-509", "-401")):
        return "B 站限制了本次访问，请稍后重试。"
    if any(code in message for code in ("-404", "-626", "404", "不存在")):
        return "用户或视频不存在，或已被删除。"
    if any(code in message for code in ("53013", "-40003", "-40301", "隐私")):
        return "该用户未公开此列表，当前账号无权查看。"
    if "-101" in message:
        return "登录已失效，请重新登录。"
    return message[:130]


def checked(response):
    response.raise_for_status()
    payload = response.json()
    if payload["code"]:
        raise ValueError(
            f"B 站 ({payload['code']}) {payload.get('message', '请求失败')}"
        )
    return payload.get("data")


def relation(uid, target=None, *, transport=None):
    secret = cookie_value()
    if not secret:
        raise ValueError("请先登录 B 站")
    with httpx.Client(
        base_url="https://api.bilibili.com/x/",
        headers=HEADERS | {"Cookie": secret},
        timeout=10,
        transport=transport,
    ) as client:
        if target is None:
            data = checked(request(client, "relation", {"fid": uid}))
            return data["attribute"] in (1, 2, 6)
        token = SimpleCookie(secret).get("bili_jct")
        if not token:
            raise ValueError("关注操作需要 bili_jct，请扫码登录或使用完整 Cookie。")
        checked(
            client.post(
                "relation/modify",
                data={
                    "fid": uid,
                    "act": 1 if target else 2,
                    "re_src": 11,
                    "csrf": token.value,
                },
            )
        )
        return target


def video_row(item):
    result = {
        "bvid": item["bvid"],
        "title": item["title"],
        "pic": item.get("pic", ""),
        "play": (item.get("stat") or {}).get("view", item.get("play", "—")),
        "duration": item.get("duration"),
        "created": item.get("pubdate"),
    }
    if item.get("owner", {}).get("mid"):
        result["creator"] = item["owner"]
    return result


def other_tab(uid, tab, stop, *, transport=None):
    headers = HEADERS.copy()
    if tab == 2:
        secret = cookie_value()
        if not secret:
            raise ValueError("请先登录后查看喜欢的视频。")
        headers["Cookie"] = secret
    with httpx.Client(
        base_url="https://api.bilibili.com/x/",
        headers=headers,
        timeout=10,
        transport=transport,
    ) as client:

        def api(path, **params):
            if stop():
                raise InterruptedError
            return checked(request(client, path, params))

        if tab == 2:
            rows = liked_videos(api("space/like/video", vmid=uid))
            return [("最近喜欢", [video_row(v) for v in rows])]
        groups = {}
        page = 1
        while True:
            data = api(
                "polymer/web-space/seasons_series_list",
                mid=uid,
                page_num=page,
                page_size=20,
            )
            items = data.get("items_lists") or {}
            before = len(groups)
            for kind, key in [("合集", "seasons_list"), ("系列", "series_list")]:
                for group in items.get(key) or []:
                    meta = group["meta"]
                    is_series = kind == "系列"
                    gid = meta["series_id" if is_series else "season_id"]
                    groups[kind, gid] = meta["name"]
            if page * 20 >= int(data.get("page", {}).get("total", len(groups))):
                break
            if len(groups) == before:
                raise ValueError("合集分页未推进，请稍后重试。")
            page += 1
        output = []
        for (kind, gid), name in groups.items():
            page = 1
            rows = {}
            while True:
                if kind == "合集":
                    data = api(
                        "polymer/web-space/seasons_archives_list",
                        mid=uid,
                        season_id=gid,
                        page_num=page,
                        page_size=30,
                    )
                else:
                    data = api(
                        "series/archives", mid=uid, series_id=gid, pn=page, ps=30
                    )
                before = len(rows)
                for v in data.get("archives") or []:
                    if v.get("bvid"):
                        rows[v["bvid"]] = video_row(v)
                info = data.get("page") or {}
                if page * int(info.get("page_size") or info.get("size") or 30) >= int(
                    info.get("total", len(rows))
                ):
                    break
                if len(rows) == before:
                    raise ValueError("视频分页未推进，请稍后重试。")
                page += 1
            output.append((f"{kind} · {name}", list(rows.values())))
        return output

import hashlib
import re
import time
from secrets import choice
from threading import Lock
from urllib.parse import urlencode

import httpx

from ..models.models import Creator, Video

ORIGIN = choice(("https://space.bilibili.com", "https://www.bilibili.com"))
HEADERS = {
    "User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/{choice((131, 132, 133))}.0.0.0 Safari/537.36",
    "Referer": ORIGIN + "/",
    "Origin": ORIGIN,
    "Accept": "application/json",
}
MIX = (
    46,
    47,
    18,
    2,
    53,
    8,
    23,
    32,
    15,
    50,
    10,
    31,
    58,
    3,
    45,
    35,
    27,
    43,
    5,
    49,
    33,
    9,
    42,
    19,
    29,
    28,
    14,
    39,
    12,
    38,
    41,
    13,
)
_lock = Lock()
_next = 0.0


def request(client, url, params=None):
    global _next
    for attempt in range(3):
        with _lock:
            time.sleep(max(0, _next - time.monotonic()))
            _next = time.monotonic() + 0.6
        try:
            response = client.get(url, params=params)
        except httpx.TransportError:
            if attempt == 2:
                raise
        else:
            if response.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                if response.status_code == 412:
                    raise ValueError("HTTP 412 · B站风控限制，请稍后重试")
                if response.status_code in (401, 403):
                    raise ValueError("登录失效或权限不足，请重新登录")
                if response.status_code >= 400:
                    raise ValueError(f"HTTP ({response.status_code})")
                if response.headers.get("content-type", "").startswith(
                    "application/json"
                ):
                    payload = response.json()
                    if (
                        isinstance(payload, dict)
                        and payload.get("code") in (-101, -403, -40301)
                        and "web-interface/nav" not in str(url)
                    ):
                        raise ValueError(
                            f"B站 ({payload['code']}) 登录失效或权限不足，请重新登录"
                        )
                return response
            delay = response.headers.get("Retry-After", "0")
            if not delay.isdigit() or int(delay) > 15:
                raise ValueError("请求受限，请稍后再试")
            time.sleep(int(delay))
        time.sleep(2**attempt)


def parse_uid(value):
    value = str(value).strip()
    short = re.search(r"(?<![\w.])b23\.tv/([a-zA-Z0-9_-]+)", value)
    if short:
        with httpx.Client(timeout=8, headers=HEADERS) as client:
            value = request(client, "https://b23.tv/" + short[1]).headers.get(
                "location", ""
            )
    match = re.fullmatch(
        r"(?:UID\s*[:：]?\s*)?([1-9][0-9]{0,17})", value, re.IGNORECASE
    ) or re.search(
        r"(?<![\w.])space\.bilibili\.com/([1-9][0-9]{0,17})(?=[/?#\s]|$)",
        value,
        re.IGNORECASE,
    )
    if not match:
        raise ValueError("请输入有效 UID 或 UP 主空间链接")
    return int(match[1])


class WBISigner:
    @staticmethod
    def sign(params, images):
        raw = "".join(
            images[k].split("/")[-1].split(".")[0] for k in ("img_url", "sub_url")
        )
        key = "".join(raw[i] for i in MIX)
        values = params | {"wts": int(time.time())}
        clean = {k: re.sub("[!'()*]", "", str(v)) for k, v in sorted(values.items())}
        clean["w_rid"] = hashlib.md5(
            (urlencode(clean) + key).encode(), usedforsecurity=False
        ).hexdigest()
        return clean


sign = WBISigner.sign


def fetch(
    value,
    page=1,
    order="pubdate",
    *,
    transport=None,
    profile_only_on_error=False,
    cookie="",
) -> tuple[int, int, str, Creator, list[Video], int]:
    raw = str(value).strip()
    if re.fullmatch(r"(?:https?://)?b23\.tv/[\w-]+(?:\?.*)?", raw):
        with httpx.Client(timeout=8, headers=HEADERS, transport=transport) as short:
            raw = request(
                short, "https://b23.tv/" + raw.split("b23.tv/")[1]
            ).headers.get("location", "")
    match = re.search(
        r"(?<![\w])(?:BV[0-9a-zA-Z]{10}|av[0-9]+)(?![\w])", raw, re.IGNORECASE
    )
    uid = None if match else parse_uid(raw)
    if page < 1 or order not in ("pubdate", "click"):
        raise ValueError("分页或排序参数无效")
    with httpx.Client(
        base_url="https://api.bilibili.com/x/",
        headers=HEADERS | ({"Cookie": cookie} if cookie else {}),
        timeout=10,
        transport=transport,
    ) as client:

        def api(path, params=None):
            payload = request(client, path, params).json()
            if payload["code"] and not (
                path == "web-interface/nav" and payload["code"] == -101
            ):
                raise ValueError(
                    f"B站 ({payload['code']}) {payload.get('message', '')}"
                )
            return payload["data"]

        if match:
            code = match[0]
            video = api(
                "web-interface/view",
                {"aid": code[2:]}
                if code[:2].lower() == "av"
                else {"bvid": "BV" + code[2:]},
            )
            owner = video["owner"]
            uid = int(owner["mid"])
            creator = Creator(
                mid=uid,
                name=owner["name"],
                face=owner.get("face", ""),
                sign="",
                fans=None,
                from_video=True,
            )
            return (
                uid,
                1,
                order,
                creator,
                [
                    Video(
                        bvid=video["bvid"],
                        title=video["title"],
                        pic=video.get("pic", ""),
                        created=video.get("pubdate", 0),
                        play=video.get("stat", {}).get("view", 0),
                        duration=video.get("duration"),
                    )
                ],
                1,
            )
        details = api("web-interface/card", {"mid": uid})
        if not details or not details.get("card"):
            raise ValueError("用户不存在")
        card = details["card"]
        creator = Creator(
            mid=uid,
            name=card["name"],
            face=card.get("face", ""),
            sign=card.get("sign") or "",
            fans=card.get("fans", details.get("follower")),
            following_count=card.get("attention"),
            likes=details.get("like_num"),
            following=details.get("following") if cookie else None,
            archives=details.get("archive_count"),
        )
        params = {
            "mid": uid,
            "pn": page,
            "ps": 30,
            "order": order,
            "platform": "web",
            "tid": 0,
            "keyword": "",
        }
        for attempt in range(2):
            try:
                images = api("web-interface/nav")["wbi_img"]
                data = api("space/wbi/arc/search", sign(params, images))
            except ValueError as exc:
                if attempt or "(-403)" not in str(exc):
                    if profile_only_on_error:
                        creator["warning"] = str(exc)
                        return uid, page, order, creator, [], 0
                    raise
            else:
                break
        videos = [
            Video(
                bvid=v["bvid"],
                title=v["title"],
                pic=v.get("pic", ""),
                created=v.get("created", 0),
                play=v.get("play", 0),
                duration=v.get("length") or v.get("duration"),
            )
            for v in data["list"]["vlist"]
        ]
        return uid, page, order, creator, videos, data["page"]["count"]

import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx
import qrcode

from ..utils.bilibili import HEADERS
from .personal import cookie_value

QR = "https://passport.bilibili.com/x/passport-login/web/qrcode/"
NAV = "https://api.bilibili.com/x/web-interface/nav"
FIELDS = ("SESSDATA", "bili_jct", "DedeUserID")


@dataclass(frozen=True)
class Account:
    name: str
    uid: int
    face: str
    vip: bool


@dataclass(frozen=True)
class Login:
    account: Account
    cookie: str = field(repr=False)


@dataclass(frozen=True)
class Challenge:
    key: str = field(repr=False)
    matrix: list = field(repr=False)


class AuthError(ValueError):
    pass


def normalize(text):
    text = re.sub(r"^cookie:\s*", "", text.strip(), flags=re.IGNORECASE)
    if not text or not text.isascii():
        raise AuthError("请输入 SESSDATA 或完整 Cookie")
    values = {}
    for pair in re.split(r"[;\r\n]+", text):
        name, _, value = pair.strip().partition("=")
        if name.strip() in FIELDS:
            values[name.strip()] = value.strip().strip('"')
    if not values and re.fullmatch(r"[A-Za-z0-9%_,.+/~:-]+={0,2}", text):
        values["SESSDATA"] = text
    if not values.get("SESSDATA") or any(
        not v or not v.isprintable() or " " in v for v in values.values()
    ):
        raise AuthError("请检查 SESSDATA 的内容和格式")
    return "; ".join(f"{k}={values[k]}" for k in FIELDS if k in values)


class AuthService:
    def __init__(self, transport=None):
        self.transport = transport

    def get(self, url, **kwargs):
        try:
            with httpx.Client(
                headers=HEADERS, transport=self.transport, timeout=8
            ) as client:
                response = client.get(url, **kwargs)
                if response.status_code == 412:
                    raise AuthError("HTTP 412 · B站风控限制，请稍后重试")
                if response.status_code in (401, 403):
                    raise AuthError("登录失效或权限不足，请重新登录")
                response.raise_for_status()
                payload = response.json()
        except AuthError:
            raise
        except (httpx.HTTPError, ValueError):
            raise AuthError("无法连接 B 站，请稍后重试") from None
        if payload.get("code") == -101:
            raise AuthError("登录已失效，请重新登录")
        if payload.get("code") != 0 or not isinstance(payload.get("data"), dict):
            raise AuthError("B 站暂时无法验证登录，请稍后重试")
        return payload["data"], response.cookies

    def generate(self):
        data, _ = self.get(QR + "generate")
        url = data.get("url", "")
        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or parts.hostname not in {"passport.bilibili.com", "account.bilibili.com"}
            or not data.get("qrcode_key")
        ):
            raise AuthError("二维码地址无效，请刷新")
        qr = qrcode.QRCode(border=4)
        qr.add_data(url)
        return Challenge(data["qrcode_key"], qr.get_matrix())

    def poll(self, key):
        data, cookies = self.get(QR + "poll", params={"qrcode_key": key})
        code = data.get("code")
        if code in (86101, 86090, 86038):
            return code
        if code != 0:
            raise AuthError("扫码状态异常，请刷新二维码")
        values = {c.name: c.value for c in cookies.jar if c.name in FIELDS}
        # Preserve percent escaping of SESSDATA in the callback URL.
        for pair in urlsplit(data.get("url", "")).query.split("&"):
            name, _, value = pair.partition("=")
            if name in FIELDS and value:
                values.setdefault(name, value)
        if not all(values.get(k) for k in FIELDS):
            raise AuthError("未收到完整登录凭据，请重新扫码")
        return self.verify("; ".join(f"{k}={values[k]}" for k in FIELDS))

    def verify(self, text):
        cookie = normalize(text)
        user, _ = self.get(NAV, headers={"Cookie": cookie})
        if not user.get("isLogin") or not user.get("uname") or not user.get("mid"):
            raise AuthError("验证失败，请检查 Cookie 是否有效")
        vip = user.get("vipStatus", (user.get("vip") or {}).get("status", 0))
        account = Account(
            user["uname"], int(user["mid"]), user.get("face", ""), vip == 1
        )
        return Login(account, cookie)

    def restore(self):
        cookie = cookie_value()
        return self.verify(cookie).account if cookie else None

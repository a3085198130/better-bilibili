from threading import Event

import httpx
import pytest

from better_bilibili.core.auth_service import AuthError, AuthService, normalize
from better_bilibili.models.database import connect
from better_bilibili.ui import login_dialog
from better_bilibili.ui.main_window import MainWindow
from better_bilibili.utils.config import Config


def test_cookie():
    assert normalize("abc%2Cxyz==") == "SESSDATA=abc%2Cxyz=="
    assert (
        normalize("Cookie: x=1; SESSDATA=abc%2Cxyz;\nbili_jct=token; DedeUserID=9")
        == "SESSDATA=abc%2Cxyz; bili_jct=token; DedeUserID=9"
    )
    with pytest.raises(AuthError):
        normalize("foo=bar")


def test_login(tmp_path, qtbot, monkeypatch):
    db = connect(tmp_path)
    w = MainWindow(Config(tmp_path, tmp_path), db)
    qtbot.addWidget(w)
    w.show()
    d = w.login_dialog
    saved = []
    monkeypatch.setattr(login_dialog, "save_cookie", saved.append)
    statuses = iter([86101, 86090, 86038, 0])

    def handler(req):
        if req.url.path.endswith("/generate"):
            data = {
                "qrcode_key": "test",
                "url": "https://account.bilibili.com/h5/account-h5/auth",
            }
        elif req.url.path.endswith("/poll"):
            data = {
                "code": next(statuses),
                "url": "https://passport.bilibili.com/?bili_jct=csrf&DedeUserID=9",
            }
            return httpx.Response(
                200,
                json={"code": 0, "data": data},
                headers={"Set-Cookie": "SESSDATA=session%2Cvalue; Path=/; Secure"},
            )
        else:
            assert req.url.host == "api.bilibili.com"
            data = {
                "isLogin": "invalid" not in req.headers["cookie"],
                "mid": 9,
                "uname": "测试用户",
                "vipStatus": 1,
            }
        return httpx.Response(200, json={"code": 0, "data": data})

    d.service = AuthService(httpx.MockTransport(handler))

    def wait():
        qtbot.waitUntil(lambda: d.pending is None)
        d.timer.stop()

    w.sidebar.account.click()
    wait()
    assert d.tabs.currentIndex() == 0 and not d.image.pixmap().isNull()
    for word in ("扫码", "确认", "过期"):
        d.poll()
        wait()
        assert word in d.status.text()
    assert not saved
    d.refresh.click()
    wait()
    d.poll()
    wait()
    assert not d.isVisible() and w.sidebar.name == "测试用户" and w.account.vip
    assert saved == ["SESSDATA=session%2Cvalue; bili_jct=csrf; DedeUserID=9"]
    assert "UID 9" in w.account_hint.text()
    d.begin("invalid")
    wait()
    assert d.isVisible() and len(saved) == 1
    d.input.setPlainText("manual")
    d.submit.click()
    wait()
    assert saved[-1] == "SESSDATA=manual" and not d.isVisible()
    gate = Event()
    verify = d.service.verify

    def slow(text):
        gate.wait(1)
        return verify(text)

    monkeypatch.setattr(d.service, "verify", slow)
    d.begin("cancelled")
    d.reject()
    gate.set()
    qtbot.waitUntil(lambda: not w.auth_pool.activeThreadCount())
    qtbot.wait(20)
    assert len(saved) == 2 and not d.timer.isActive()
    w.tray.hide()
    w.close()
    db.close()

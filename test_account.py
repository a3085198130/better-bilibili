from PySide6.QtWidgets import QMessageBox, QPushButton

from better_bilibili.core.auth_service import Account, Challenge
from better_bilibili.models.database import connect
from better_bilibili.ui import main_window
from better_bilibili.utils.config import Config


def test_account(tmp_path, qtbot, monkeypatch):
    db = connect(tmp_path)
    w = main_window.MainWindow(Config(tmp_path, tmp_path), db)
    qtbot.addWidget(w)
    w.show()
    w.activateWindow()
    qtbot.wait(50)
    monkeypatch.setattr(w.auth, "generate", lambda: Challenge("test", [[True]]))
    w.sidebar.account.click()
    assert w.login_dialog.isVisible()
    w.login_dialog.reject()
    monkeypatch.setattr(
        w.auth, "restore", lambda: Account("听雪楼『沧』", 123, "", True)
    )
    w.verify_account()
    qtbot.waitUntil(lambda: bool(w.sidebar.name))
    assert not w.sidebar.dot.isHidden()
    assert w.login_link.property("online") and "已登录" in w.login_link.text()
    w.login_link.click()
    assert w.stack.currentIndex() == 11 and not w.login_dialog.isVisible()
    w.tray.activate(type(w.tray).ActivationReason.Context)
    assert w.tray.menu.isVisible()
    w.tray.menu.hide()
    w.tray.toggle.trigger()
    assert w.tray.toggle.text() == "恢复监控"
    w.tray.toggle.trigger()
    w.navigate(0)
    w.sidebar.account.click()
    qtbot.wait(50)
    assert w.popup.isVisible()
    w.popup.findChild(QPushButton, "preferences").click()
    assert w.focusWidget() == w.cookie_field
    saved = []
    monkeypatch.setattr(main_window, "save_cookie", saved.append)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.No)
    w.logout()
    assert w.sidebar.name and not saved
    old = w.video_pages[1].cancel
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)
    w.sidebar.account.click()
    w.popup.findChild(QPushButton, "logout").click()
    assert saved == [""] and not w.sidebar.name and old.is_set()
    assert not w.login_link.property("online") and "重新登录" in w.login_link.text()
    w.navigate(0)
    db.execute("INSERT INTO DownloadTask(status) VALUES ('completed')")
    w.manager.changed.emit()
    assert w.home.values[0].text() == "1 个"
    w.manager.active[100] = None
    w.manager.changed.emit()
    assert "正在下载 1" in w.activity.currentMessage()
    w.manager.active.clear()
    w.tray.hide()
    w.close()
    db.close()

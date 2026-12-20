from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QLineEdit, QPushButton

from better_bilibili.models.database import connect
from better_bilibili.ui.controls import Stepper, Switch
from better_bilibili.ui.main_window import MainWindow
from better_bilibili.utils.config import Config


def test_compact_controls(tmp_path, qtbot):
    db = connect(tmp_path)
    w = MainWindow(Config(tmp_path), db)
    qtbot.addWidget(w)
    w.resize(1200, 800)
    w.show()
    w.navigate(11)
    w.categories.button(1).click()
    qtbot.waitUntil(lambda: w.sidebar.scroll.verticalScrollBar().maximum() == 0)
    assert not QIcon("bbicons:chevron.svg").pixmap(16, 16).isNull()
    assert w.sidebar.width() == 200
    assert w.sidebar.group.button(11).height() == 42
    w.sidebar.collapse(True)
    assert w.sidebar.width() == 68
    spin = next(b for b in w.findChildren(Stepper) if b.isVisible())
    qtbot.mouseClick(spin.buttons[0], Qt.LeftButton)
    assert spin.value() == 1 and not spin.buttons[0].isEnabled()
    qtbot.mouseClick(spin.buttons[1], Qt.LeftButton)
    assert spin.value() == 2
    qtbot.keyClick(spin, Qt.Key_Up)
    assert spin.value() == 3
    switch = next(b for b in w.findChildren(Switch) if b.isVisible())
    before = switch.isChecked()
    qtbot.mouseClick(switch, Qt.LeftButton)
    assert switch.isChecked() != before
    w.tray.hide()
    w.close()
    db.close()


def test_download_directory_survives_restart(tmp_path, qtbot):
    target = tmp_path / "我的 视频"
    for first in (True, False):
        cfg = Config(tmp_path)
        db = connect(tmp_path)
        window = MainWindow(cfg, db)
        qtbot.addWidget(window)
        window.navigate(11)
        window.categories.button(1).click()
        window.show()
        field = window.findChild(QLineEdit, "downloadDirectory")
        if first:
            save = next(
                b for b in window.findChildren(QPushButton) if b.text() == "保存"
            )
            assert save.isVisible()
            field.setText(str(target))
            save.click()
            assert target.is_dir() and cfg.data["download_dir"] == str(target)
            field.setText(" ")
            save.click()
            assert cfg.data["download_dir"] == str(target)
        else:
            assert field.text() == str(target)
        window.tray.hide()
        window.close()
        db.close()

import httpx
from PySide6.QtCore import QThread, Signal

from ..core.personal import cookie_value
from ..core.user_space import explain, other_tab, relation
from ..utils.bilibili import fetch


class ParseWorker(QThread):
    parsed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        value,
        page=1,
        order="pubdate",
        parent=None,
        *,
        action="space",
        logged=False,
        target=None,
    ):
        super().__init__(parent)
        self.value, self.page, self.order = value, page, order
        self.action, self.logged, self.target = action, logged, target

    def parse(self):
        if self.action == "relation":
            return relation(self.value, self.target)
        if self.action in ("groups", "likes"):
            return other_tab(
                self.value,
                1 if self.action == "groups" else 2,
                self.isInterruptionRequested,
            )
        secret = cookie_value() if self.logged else ""

        def get(value, page):
            if self.isInterruptionRequested():
                raise InterruptedError
            return fetch(
                value,
                page,
                self.order,
                profile_only_on_error=self.action == "space",
                cookie=secret,
            )

        uid, page, order, creator, videos, total = get(self.value, self.page)
        if creator.get("from_video"):
            original = videos
            uid, page, order, creator, videos, total = get(uid, 1)
            if creator.get("warning"):
                videos = original
        if self.action == "all":
            result = {v["bvid"]: v for v in videos}
            pages = (total + 29) // 30
            for n in range(2, pages + 1):
                self.progress.emit(f"正在读取作品 {n} / {pages} 页…")
                more = get(uid, n)[4]
                result.update((v["bvid"], v) for v in more)
            if len(result) < total:
                raise ValueError("投稿列表发生变化或部分作品不可见，请刷新后重试。")
            return result
        return uid, page, order, creator, videos, total

    def run(self):
        try:
            result = self.parse()
        except httpx.HTTPError:
            self.failed.emit("网络连接失败，请检查网络后重试。")
        except ValueError as exc:
            self.failed.emit(explain(str(exc)))
        except (KeyError, TypeError, IndexError):
            self.failed.emit("B 站返回的数据不完整，请稍后重试。")
        except Exception:  # noqa: BLE001
            self.failed.emit("读取失败，请稍后重试。")
        else:
            if not self.isInterruptionRequested():
                self.parsed.emit(result)

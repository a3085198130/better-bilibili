from PySide6.QtCore import QObject, QRunnable, Signal


class Result(QObject):
    done = Signal(object)
    failed = Signal(str)


class Worker(QRunnable):
    def __init__(self, fn, *args):
        super().__init__()
        self.fn, self.args = fn, args
        self.result = Result()

    def run(self):
        try:
            value = self.fn(*self.args)
        except Exception as exc:  # noqa: BLE001 - forward worker failures to Qt
            self.result.failed.emit(str(exc))
        else:
            self.result.done.emit(value)

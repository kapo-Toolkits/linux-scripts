"""Anything that may take a moment runs in Qt's thread pool; the answer comes back in the interface thread."""
from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

log = logging.getLogger("linux_toolkit.worker")


class _Signals(QObject):
    done = Signal(object, object)           # result, exception


class _Job(QRunnable):
    def __init__(self, function, signals):
        super().__init__()
        self.function, self.signals = function, signals

    def run(self):
        try:
            result, error = self.function(), None
        except Exception as exc:            # handed to the interface, which says it to the user
            log.info("background job failed: %s", exc)
            result, error = None, exc
        try:
            self.signals.done.emit(result, error)
        except RuntimeError:                # the window is gone
            pass


class Background(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(4)
        self._pending = set()

    def run(self, function, done, failed=None):
        signals = _Signals(self)
        self._pending.add(signals)

        def finished(result, error):
            self._pending.discard(signals)
            signals.deleteLater()
            if error is None:
                done(result)
            elif failed:
                failed(error)

        signals.done.connect(finished)
        self.pool.start(_Job(function, signals))

    @property
    def idle(self) -> bool:
        return not self._pending

    def shutdown(self, milliseconds: int = 3000) -> None:
        self.pool.clear()
        self.pool.waitForDone(milliseconds)

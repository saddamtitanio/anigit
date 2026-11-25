"""Background task runner (L1) so backend calls never freeze the UI thread."""

from __future__ import annotations

from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class WorkerSignals(QObject):
    progress = Signal(int, str)
    finished = Signal(object)
    error = Signal(object)


class BackendWorker(QRunnable):
    def __init__(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.signals = WorkerSignals()

    def run(self) -> None:
        try:
            def _report(pct: int, msg: str) -> None:
                self.signals.progress.emit(pct, msg)

            result = self.fn(*self.args, on_progress=_report, **self.kwargs)
            self.signals.finished.emit(result)
        except Exception as exc:
            self.signals.error.emit(exc)


class TaskRunner(QObject):
    """Coordinates background jobs and forwards progress to the main window."""

    busy_changed = Signal(bool, int, str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.pool = QThreadPool.globalInstance()
        self._active = 0
        self._workers: list[BackendWorker] = []

    def run(
        self,
        fn: Callable[..., Any],
        *args: Any,
        on_success: Optional[Callable[[Any], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
        on_progress: Optional[Callable[[int, str], None]] = None,
        label: str = "Working...",
        **kwargs: Any,
    ) -> None:
        worker = BackendWorker(fn, *args, **kwargs)
        self._workers.append(worker)
        self._active += 1
        self.busy_changed.emit(True, 10, label)

        def _prog(pct: int, msg: str) -> None:
            self.busy_changed.emit(True, pct, msg)
            if on_progress:
                on_progress(pct, msg)

        def _done(res: Any) -> None:
            self._finish(worker)
            if on_success:
                on_success(res)

        def _err(exc: Exception) -> None:
            self._finish(worker)
            if on_error:
                on_error(exc)

        worker.signals.progress.connect(_prog)
        worker.signals.finished.connect(_done)
        worker.signals.error.connect(_err)
        self.pool.start(worker)

    def _finish(self, worker: BackendWorker) -> None:
        if worker in self._workers:
            self._workers.remove(worker)
        self._active = max(0, self._active - 1)
        if self._active == 0:
            self.busy_changed.emit(False, 100, "Ready")

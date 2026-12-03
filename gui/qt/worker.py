"""Runs slow ViewModel work (API requests, downloads) off the UI thread.

QThreadPool + QRunnable; results come back through Qt signals, which Qt
delivers on the UI thread (queued connection), so Views and ViewModels
are only ever touched there."""

from __future__ import annotations

from typing import Callable

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal


class _Signals(QObject):
    progress = pyqtSignal(int, int, str)
    done = pyqtSignal(object)
    failed = pyqtSignal(object)


class Task(QRunnable):
    def __init__(self, fn: Callable[[Callable[[int, int, str], None]], object]) -> None:
        super().__init__()
        self.fn = fn
        self.signals = _Signals()

    def run(self) -> None:
        try:
            result = self.fn(self.signals.progress.emit)
        except Exception as exc:  # reported to the View, never crashes the app
            self.signals.failed.emit(exc)
        else:
            self.signals.done.emit(result)


def start(task: Task) -> Task:
    QThreadPool.globalInstance().start(task)
    return task

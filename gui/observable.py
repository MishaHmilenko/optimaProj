"""Tiny framework-free Observer used by the ViewModels.

A View subscribes to an Event and updates its widgets; the ViewModel
never knows which toolkit (Qt, a test, a future web client) listens.
"""

from __future__ import annotations

from typing import Callable


class Event:
    def __init__(self) -> None:
        self._handlers: list[Callable] = []

    def subscribe(self, handler: Callable) -> Callable[[], None]:
        self._handlers.append(handler)
        return lambda: self._handlers.remove(handler)

    def emit(self, *args) -> None:
        for handler in list(self._handlers):
            handler(*args)

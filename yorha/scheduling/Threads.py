"""Cooperative: every wait goes through sleep() or checkpoint(); only the macro thread stops or pauses."""

from __future__ import annotations

import threading


class MacroStopped(BaseException):
    """BaseException so ported code's `except Exception` does not swallow it."""


_stop = threading.Event()
_running = threading.Event()
_running.set()
_local = threading.local()


def MarkMacroThread() -> None:
    _local.is_macro = True


def IsMacroThread() -> bool:
    return getattr(_local, "is_macro", False)


def RequestStop() -> None:
    _stop.set()
    _running.set()


def ClearStop() -> None:
    _stop.clear()


def StopRequested() -> bool:
    return _stop.is_set()


def SetPaused(paused: bool) -> None:
    if paused:
        _running.clear()
    else:
        _running.set()


def IsPaused() -> bool:
    return not _running.is_set()


def Checkpoint() -> None:
    if not IsMacroThread():
        return
    while not _running.wait(0.05):
        if _stop.is_set():
            break
    if _stop.is_set():
        raise MacroStopped()


def WaitEvent(event: threading.Event, timeoutMs: float | None = None) -> bool:
    """Short slices so a stop or pause applies; a pause does not count towards the timeout."""
    remaining = None if (timeoutMs is None) else (timeoutMs / 1000)
    while True:
        Checkpoint()
        slices = 0.05 if (remaining is None) else min(0.05, remaining)
        if event.wait(slices):
            return True
        if remaining is not None:
            remaining -= slices
            if remaining <= 0:
                return False

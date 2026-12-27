"""Marked input of our own that only a living hook sees, and swallows."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

from yorha import Win32Api as api
from yorha.keyboard.HotkeyMatcher import MENU_MASK_KEY
from yorha.keyboard.Input import KEYEVENTF_KEYUP

MOUSEEVENTF_MOVE = 0x0001
# per process, so two running apps do not swallow each other's
PING_MARK = 0x59000000 | (os.getpid() & 0x00FFFFFF)

_answered: set[str] = set()


class LastInputInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def LastInputTick() -> int | None:
    info = LastInputInfo(ctypes.sizeof(LastInputInfo), 0)
    if not api.GetLastInputInfo(ctypes.byref(info)):
        return None
    return info.dwTime


def Answer(device: str, extraInfo: int) -> bool:
    """Hook thread: whether the event is our ping, which goes no further."""
    if extraInfo != PING_MARK:
        return False
    _answered.add(device)
    return True


def _Events() -> list[api.INPUT]:
    key = api.INPUT(type=api.INPUT_KEYBOARD)
    key.u.ki = api.KEYBDINPUT(MENU_MASK_KEY.vk, 0, KEYEVENTF_KEYUP, 0, PING_MARK)
    events = [key]
    # there and back: a hook never sees a move of zero, and a dead one lets the pair through to the game
    for dx in (1, -1):
        move = api.INPUT(type=api.INPUT_MOUSE)
        move.u.mi = api.MOUSEINPUT(dx, 0, 0, MOUSEEVENTF_MOVE, 0, PING_MARK)
        events.append(move)
    return events


def HooksAlive() -> bool | None:
    """None when Windows let no input through (secure desktop). SendInput returns after the hooks ran."""
    _answered.clear()
    events = _Events()
    sentTick = api.GetTickCount()
    sent = api.SendInput(len(events), (api.INPUT * len(events))(*events), ctypes.sizeof(api.INPUT))
    if _answered == {"keyboard", "mouse"}:
        return True
    inputTick = LastInputTick()
    if (sent != len(events)) or (inputTick is None) or (((inputTick - sentTick) & 0xFFFFFFFF) > 0x7FFFFFFF):
        return None
    return False

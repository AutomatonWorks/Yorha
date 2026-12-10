"""Hotkeys Windows itself delivers (RegisterHotKey) to a thread of their own, with its own message loop.
They keep firing when the low-level hook is gone or slow, the hotkey dispatcher is busy, or every hook
hotkey is suspended. Windows swallows the key: the focused window never sees it."""

from __future__ import annotations

import ctypes
import itertools
import queue
import threading
from collections.abc import Callable
from ctypes import wintypes
from typing import NamedTuple

from yorha import Win32Api as api
from yorha.HotkeyMatcher import HotkeySpec, IsMouseHotkey

WM_HOTKEY = 0x0312
WM_APP_REQUEST = 0x8001
PM_NOREMOVE = 0x0000
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
# a held key fires once, not once per autorepeat
MOD_NOREPEAT = 0x4000
MODIFIER_FLAGS = {"^": MOD_CONTROL, "!": MOD_ALT, "+": MOD_SHIFT, "#": MOD_WIN}
REQUEST_TIMEOUT_S = 2.0


class _Entry(NamedTuple):
    hotkeyId: int
    modifiers: int
    vk: int
    onPress: Callable[[], None]


_thread: dict = {"thread": None, "id": 0}
_ready = threading.Event()
_requests: queue.Queue[Callable[[], None]] = queue.Queue()
# hotkey name -> its registration; touched only on the loop thread
_registered: dict[str, _Entry] = {}
# switched Off: still known, but released by Windows so the focused window gets the key
_off: set[str] = set()
_ids = itertools.count(1)


def Supported(spec: HotkeySpec) -> bool:
    """RegisterHotKey takes one keyboard key with exact modifiers: no combos, releases, wildcards or mouse."""
    return (spec.prefix is None) and (not spec.onRelease) and (not spec.wildcard) and (not IsMouseHotkey(spec))


def Register(spec: HotkeySpec, onPress: Callable[[], None]) -> bool:
    """Registers `spec` so each press calls onPress on the system hotkey thread, which must return at once.
    False when Windows refuses it (another program owns the key) or the spec is not Supported."""
    if not Supported(spec):
        return False
    modifiers = MOD_NOREPEAT
    for symbol in spec.modifiers:
        modifiers |= MODIFIER_FLAGS[symbol]

    def Add() -> bool:
        _Remove(spec.name)
        hotkeyId = next(_ids)
        if not api.RegisterHotKey(None, hotkeyId, modifiers, spec.key.vk):
            return False
        _registered[spec.name] = _Entry(hotkeyId, modifiers, spec.key.vk, onPress)
        return True

    return bool(_OnLoopThread(Add))


def SetEnabled(name: str, enabled: bool) -> bool:
    """Switches a registered hotkey On or Off; Off gives the key back to the focused window. False when
    `name` is not registered, or Windows refuses it back (another program took the key while it was Off)."""
    if _thread["id"] == 0:
        return False

    def Switch() -> bool:
        entry = _registered.get(name)
        if entry is None:
            return False
        if enabled and (name in _off):
            if not api.RegisterHotKey(None, entry.hotkeyId, entry.modifiers, entry.vk):
                return False
            _off.discard(name)
        elif (not enabled) and (name not in _off):
            api.UnregisterHotKey(None, entry.hotkeyId)
            _off.add(name)
        return True

    return bool(_OnLoopThread(Switch))


def UnregisterAll() -> None:
    if _thread["id"] == 0:
        return

    def RemoveAll() -> None:
        for name in list(_registered):
            _Remove(name)

    _OnLoopThread(RemoveAll)


def _Remove(name: str) -> None:
    entry = _registered.pop(name, None)
    if (entry is not None) and (name not in _off):
        api.UnregisterHotKey(None, entry.hotkeyId)
    _off.discard(name)


def _OnLoopThread(fn: Callable[[], object]) -> object:
    """RegisterHotKey binds the hotkey to the calling thread's message queue, so it runs on the loop thread."""
    _EnsureThread()
    done = threading.Event()
    result = []

    def Run() -> None:
        try:
            result.append(fn())
        finally:
            done.set()

    _requests.put(Run)
    api.PostThreadMessageW(_thread["id"], WM_APP_REQUEST, 0, 0)
    done.wait(REQUEST_TIMEOUT_S)
    return result[0] if result else None


def _EnsureThread() -> None:
    if (_thread["thread"] is not None) and _thread["thread"].is_alive():
        return
    _ready.clear()
    _thread["thread"] = threading.Thread(target=_Loop, name="system-hotkeys", daemon=True)
    _thread["thread"].start()
    _ready.wait(REQUEST_TIMEOUT_S)


def _Loop() -> None:
    message = wintypes.MSG()
    # creates the thread's message queue, so PostThreadMessage reaches it from now on
    api.PeekMessageW(ctypes.byref(message), None, 0, 0, PM_NOREMOVE)
    _thread["id"] = api.GetCurrentThreadId()
    _ready.set()
    try:
        while api.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_HOTKEY:
                _Fire(message.wParam)
            elif message.message == WM_APP_REQUEST:
                _RunRequests()
    finally:
        for name in list(_registered):
            _Remove(name)
        _thread["id"] = 0


def _Fire(hotkeyId: int) -> None:
    for entry in _registered.values():
        if entry.hotkeyId == hotkeyId:
            entry.onPress()
            return


def _RunRequests() -> None:
    while True:
        try:
            request = _requests.get_nowait()
        except queue.Empty:
            return
        request()

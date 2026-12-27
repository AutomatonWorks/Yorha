"""The hook thread only decides and queues; the dispatcher thread runs the callbacks."""

from __future__ import annotations

import ctypes
import functools
import logging
import queue
import sys
import threading
from collections.abc import Callable
from ctypes import wintypes

from yorha import Win32Api as api
from yorha.keyboard import HookPing, HotkeyContext, InputCapture, InputLevel, KeyCodes, SystemHotkeys
from yorha.keyboard import Input as ahk_input
from yorha.keyboard.HotkeyMatcher import MENU_MASK_KEY, Decision, HotkeyMatcher, IsMouseHotkey, ParseHotkey
from yorha.keyboard.KeyCodes import KeyCode

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14
HC_ACTION = 0
WM_QUIT = 0x0012
WM_APP_INSTALL_MOUSE = 0x8001
WM_APP_REINSTALL = 0x8002
# input the system saw this long after the hooks' last event is worth a ping
HOOK_SILENCE_MS = 1500
# only when more unseen input follows the first within this long
DROP_CONFIRM_MS = 5000
LLKHF_EXTENDED = 0x01
LLKHF_INJECTED = 0x10
LLMHF_INJECTED = 0x01
KEY_UP_MESSAGES = (0x0101, 0x0105)
# mouse message -> (vk, up); X buttons read the button from mouseData
MOUSE_BUTTON_MESSAGES = {
    0x0201: (0x01, False), 0x0202: (0x01, True), 0x0204: (0x02, False), 0x0205: (0x02, True),
    0x0207: (0x04, False), 0x0208: (0x04, True), 0x020B: (0x05, False), 0x020C: (0x05, True),
}
WM_MOUSEWHEEL = 0x020A
WM_MOUSEHWHEEL = 0x020E
XBUTTON2 = 2
STOP_TIMEOUT_S = 2.0

log = logging.getLogger(__name__)

if sys.platform == "win32":
    _kernel32 = ctypes.windll.kernel32
# GetTickCount of the last event either hook saw
_lastEvent = [0]

_matcher = HotkeyMatcher()
_callbacks: dict[str, Callable[[str], object]] = {}
# Panic hotkeys Windows delivers (SystemHotkeys): hotkey key -> the name they were registered with
_systemNames: dict[str, str] = {}
_lock = threading.Lock()
_queue: queue.Queue[Callable[[], object] | None] = queue.Queue()
_hook = {"thread": None, "thread_id": 0, "keyboard": None, "mouse": None, "dispatcher": None}
_ready = threading.Event()


# ---- registration ----


def _Key(name: str) -> str:
    return name.strip().lower()


def Hotkey(name: str, callback: Callable[[str], object] | None = None, options: str = "") -> None:
    """Option "Panic" (not AHK): each press on its own thread, fires even suspended, via RegisterHotKey when Windows allows."""
    words = {word.lower() for word in options.split()}
    key = _Key(name)
    if (callback is not None) and ("panic" in words) and _RegisterSystemHotkey(name, callback):
        with _lock:
            _systemNames[key] = name
        return
    with _lock:
        systemName = _systemNames.get(key)
    if (callback is None) and (systemName is not None):
        _SwitchSystemHotkey(systemName, words)
        return
    with _lock:
        if callback is None:
            if key not in _matcher.hotkeys:
                raise ValueError(f"Nonexistent hotkey: {name}")
        else:
            _matcher.hotkeys[key] = ParseHotkey(name)
            _callbacks[key] = callback
            _matcher.enabled.add(key)
        if "off" in words:
            _matcher.enabled.discard(key)
        elif "on" in words:
            _matcher.enabled.add(key)
        if "s" in words:
            _matcher.exempt.add(key)
        elif "s0" in words:
            _matcher.exempt.discard(key)
        for word in words:
            if (word[:1] == "i") and word[1:].isdigit():
                _matcher.levels[key] = int(word[1:])
        if "panic" in words:
            _matcher.panic.add(key)
        needsMouse = IsMouseHotkey(_matcher.hotkeys[key])
    if needsMouse and _hook["thread_id"] and (_hook["mouse"] is None):
        api.PostThreadMessageW(_hook["thread_id"], WM_APP_INSTALL_MOUSE, 0, 0)


def _RegisterSystemHotkey(name: str, callback: Callable[[str], object]) -> bool:
    spec = ParseHotkey(name)
    if SystemHotkeys.Register(spec, lambda: _StartOwnThread(callback, name, _kernel32.GetTickCount())):
        return True
    log.warning("Panic hotkey %s runs on the hook: Windows does not take it as a system hotkey", name)
    return False


def _SwitchSystemHotkey(name: str, words: set[str]) -> None:
    if "off" in words:
        SystemHotkeys.SetEnabled(name, False)
    elif ("on" in words) and (not SystemHotkeys.SetEnabled(name, True)):
        log.warning("Panic hotkey %s could not be switched back on: another program owns the key", name)


def ClearHotkeys() -> None:
    SystemHotkeys.UnregisterAll()
    with _lock:
        _systemNames.clear()
        _matcher.hotkeys.clear()
        _matcher.enabled.clear()
        _matcher.exempt.clear()
        _matcher.panic.clear()
        _matcher.levels.clear()
        _matcher.ClearPending()
        _callbacks.clear()


def Suspend(state: bool | None = None) -> bool:
    with _lock:
        _matcher.suspended = (not _matcher.suspended) if (state is None) else state
        return _matcher.suspended


def Suspended() -> bool:
    return _matcher.suspended


def SetSuspendExempt(name: str, exempt: bool = True) -> None:
    with _lock:
        if exempt:
            _matcher.exempt.add(_Key(name))
        else:
            _matcher.exempt.discard(_Key(name))


def PhysicalKeyDown(key: KeyCode) -> bool | None:
    """None when the hook that would see `key` is not running."""
    if _hook["keyboard"] is None:
        return None
    if key.isMouse and (_hook["mouse"] is None):
        return None
    with _lock:
        return _matcher.PhysicalDown(key)


# ---- hook thread ----


def _SystemKeyDown(vk: int) -> bool:
    return (api.GetAsyncKeyState(vk) & 0x8000) != 0


def _Decide(vk: int, extended: bool, up: bool, level: int | None) -> bool:
    """Hook thread: Windows drops a hook whose callback is slow."""
    with _lock:
        if not up:
            _matcher.ForgetReleased(_SystemKeyDown)
        decision: Decision = _matcher.event(vk, extended, up, level)
        # decision.fire holds the hotkey names as registered (A_ThisHotkey); the tables are keyed by _key(name)
        callbacks = [(_callbacks[_Key(name)], name, _Key(name) in _matcher.panic) for name in decision.fire]
    pressedTick = _kernel32.GetTickCount()
    for callback, name, panic in callbacks:
        if panic:
            _StartOwnThread(callback, name, pressedTick)
        else:
            _queue.put(functools.partial(_RunHotkey, callback, name, pressedTick))
    if decision.mask:
        ahk_input.TapKey(MENU_MASK_KEY)
    if decision.replay is not None:
        ahk_input.TapKey(decision.replay)
    return decision.suppress


def _HotkeysSee(injected: bool, level: int | None) -> bool:
    return (not injected) or ((level is not None) and (level > 0))


def _OnKeyEvent(info: api.KBDLLHOOKSTRUCT, up: bool) -> bool:
    extended = bool(info.flags & LLKHF_EXTENDED)
    injected = (info.flags & LLKHF_INJECTED) != 0
    level = InputLevel.LevelOf(info.dwExtraInfo) if injected else None
    if level is None:
        HotkeyContext.RecordKey(KeyCodes.KeyName(KeyCode(info.vkCode, 0, extended)), up)
    if injected:
        with _lock:
            _matcher.NoteGenerated(info.vkCode)
    else:
        HotkeyContext.RecordPhysical("keyboard")
    if _HotkeysSee(injected, level) and _Decide(info.vkCode, extended, up, level):
        return True
    with _lock:
        held = frozenset(_matcher.held)
    return InputCapture.Feed(info.vkCode, info.scanCode, extended, up, level, held)


def _KeyboardProc(code: int, wParam: int, lParam: int) -> int:
    if code == HC_ACTION:
        _lastEvent[0] = _kernel32.GetTickCount()
        info = api.KBDLLHOOKSTRUCT.from_address(lParam)
        if HookPing.Answer("keyboard", info.dwExtraInfo):
            return 1
        if _OnKeyEvent(info, wParam in KEY_UP_MESSAGES):
            return 1
    return api.CallNextHookEx(None, code, wParam, lParam)


def _MouseVk(wParam: int, info: api.MSLLHOOKSTRUCT) -> tuple[int, bool] | None:
    if wParam in MOUSE_BUTTON_MESSAGES:
        vk, up = MOUSE_BUTTON_MESSAGES[wParam]
        if (vk == 0x05) and ((info.mouseData >> 16) == XBUTTON2):
            vk = 0x06
        return vk, up
    if wParam in (WM_MOUSEWHEEL, WM_MOUSEHWHEEL):
        delta = ctypes.c_short(info.mouseData >> 16).value
        if wParam == WM_MOUSEWHEEL:
            return (0x9F if (delta > 0) else 0x9E), False
        return (0x9D if (delta > 0) else 0x9C), False
    return None


def _OnMouseEvent(wParam: int, info: api.MSLLHOOKSTRUCT) -> bool:
    injected = (info.flags & LLMHF_INJECTED) != 0
    level = InputLevel.LevelOf(info.dwExtraInfo) if injected else None
    if not injected:
        HotkeyContext.RecordPhysical("mouse")
    event = _MouseVk(wParam, info)
    if event is None:
        return False
    if level is None:
        HotkeyContext.RecordKey(KeyCodes.KeyName(KeyCode(event[0])), event[1])
    return _HotkeysSee(injected, level) and _Decide(event[0], False, event[1], level)


def _MouseProc(code: int, wParam: int, lParam: int) -> int:
    if code == HC_ACTION:
        _lastEvent[0] = _kernel32.GetTickCount()
        info = api.MSLLHOOKSTRUCT.from_address(lParam)
        if HookPing.Answer("mouse", info.dwExtraInfo):
            return 1
        if _OnMouseEvent(wParam, info):
            return 1
    return api.CallNextHookEx(None, code, wParam, lParam)


# Kept referenced for the life of the module: Windows calls them after SetWindowsHookEx returns.
_KEYBOARD_PROC = api.HOOKPROC(_KeyboardProc)
_MOUSE_PROC = api.HOOKPROC(_MouseProc)


def _Install(kind: int) -> int:
    proc = _KEYBOARD_PROC if (kind == WH_KEYBOARD_LL) else _MOUSE_PROC
    handle = api.SetWindowsHookExW(kind, proc, api.GetModuleHandleW(None), 0)
    if not handle:
        raise OSError(ctypes.get_last_error(), "SetWindowsHookEx failed")
    HotkeyContext.HookInstalled("keyboard" if (kind == WH_KEYBOARD_LL) else "mouse", True)
    return handle


def _AnyMouseHotkey() -> bool:
    with _lock:
        return any(IsMouseHotkey(spec) for spec in _matcher.hotkeys.values())


def _HookLoop() -> None:
    _hook["thread_id"] = api.GetCurrentThreadId()
    _hook["keyboard"] = _Install(WH_KEYBOARD_LL)
    if _AnyMouseHotkey():
        _hook["mouse"] = _Install(WH_MOUSE_LL)
    _lastEvent[0] = _kernel32.GetTickCount()
    _ready.set()
    message = wintypes.MSG()
    try:
        while api.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if (message.message == WM_APP_INSTALL_MOUSE) and (_hook["mouse"] is None):
                _hook["mouse"] = _Install(WH_MOUSE_LL)
            elif message.message == WM_APP_REINSTALL:
                _Reinstall()
    finally:
        for kind in ("keyboard", "mouse"):
            if _hook[kind] is not None:
                api.UnhookWindowsHookEx(_hook[kind])
                _hook[kind] = None
                HotkeyContext.HookInstalled(kind, False)
        _hook["thread_id"] = 0


def _Reinstall() -> None:
    for kind, hookType in (("keyboard", WH_KEYBOARD_LL), ("mouse", WH_MOUSE_LL)):
        if _hook[kind] is not None:
            api.UnhookWindowsHookEx(_hook[kind])
            _hook[kind] = _Install(hookType)
    _lastEvent[0] = _kernel32.GetTickCount()


# ---- watchdog ----


# GetLastInputInfo tick of the first input
_suspect: list[int | None] = [None]


def HookDropped(trace: Callable[[str], object] = log.debug) -> bool:
    """Unseen input is only a hint: a mouse report without movement reaches no hook either. The ping proves it."""
    if (_hook["mouse"] is None) or (_hook["thread_id"] == 0):
        return False
    inputTick = HookPing.LastInputTick()
    if inputTick is None:
        return False
    unseenMs = (inputTick - _lastEvent[0]) & 0xFFFFFFFF
    if (unseenMs > 0x7FFFFFFF) or (unseenMs < HOOK_SILENCE_MS):
        _suspect[0] = None
        return False
    if not _Suspicious(inputTick):
        return False
    _suspect[0] = None
    alive = HookPing.HooksAlive()
    if alive is None:
        trace("Input the hooks did not see, and Windows let no test input through")
        return False
    if alive:
        trace("Input the hooks did not see, but they answer")
        return False
    api.PostThreadMessageW(_hook["thread_id"], WM_APP_REINSTALL, 0, 0)
    return True


def _Suspicious(inputTick: int) -> bool:
    suspect = _suspect[0]
    if (suspect is None) or (((inputTick - suspect) & 0xFFFFFFFF) > DROP_CONFIRM_MS):
        _suspect[0] = inputTick
        return False
    return inputTick != suspect


# ---- dispatcher ----


def _RunHotkey(callback: Callable[[str], object], name: str, pressedTick: int) -> None:
    HotkeyContext.HotkeyStarted(name, pressedTick)
    try:
        callback(name)
    except Exception:
        log.exception("Hotkey %s callback raised", name)
    finally:
        HotkeyContext.HotkeyFinished()


def _StartOwnThread(callback: Callable[[str], object], name: str, pressedTick: int) -> None:
    threading.Thread(target=_RunHotkey, args=(callback, name, pressedTick), name=f"hotkey {name}",
                     daemon=True).start()


def Dispatch(callback: Callable[[], object]) -> None:
    _queue.put(callback)


def _DispatchLoop() -> None:
    while True:
        item = _queue.get()
        if item is None:
            return
        try:
            item()
        except Exception:
            log.exception("Dispatched callback raised")


def Start() -> None:
    if (_hook["thread"] is not None) and _hook["thread"].is_alive():
        return
    _ready.clear()
    _hook["dispatcher"] = threading.Thread(target=_DispatchLoop, name="ahk-hotkey-dispatch", daemon=True)
    _hook["dispatcher"].start()
    _hook["thread"] = threading.Thread(target=_HookLoop, name="ahk-hotkey-hook", daemon=True)
    _hook["thread"].start()
    _ready.wait(STOP_TIMEOUT_S)


def Stop() -> None:
    thread = _hook["thread"]
    if (thread is None) or not thread.is_alive():
        return
    api.PostThreadMessageW(_hook["thread_id"], WM_QUIT, 0, 0)
    thread.join(STOP_TIMEOUT_S)
    _queue.put(None)
    _hook["dispatcher"].join(STOP_TIMEOUT_S)
    _hook["thread"] = None

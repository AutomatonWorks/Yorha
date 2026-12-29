import sys
import threading

import pytest

from yorha import Suspend
from yorha import Win32Api as api
from yorha.keyboard import Hotkeys, SystemHotkeys
from yorha.keyboard.HotkeyMatcher import ParseHotkey

windowsOnly = pytest.mark.skipif(sys.platform != "win32", reason="needs RegisterHotKey")
# a combo no keyboard has, so the test never steals a key somebody uses
TEST_HOTKEY = "^!+F24"
FIRE_TIMEOUT_S = 2.0
TEST_MODIFIERS = SystemHotkeys.MOD_CONTROL | SystemHotkeys.MOD_ALT | SystemHotkeys.MOD_SHIFT
VK_F24 = 0x87


@pytest.mark.parametrize("name", ["Insert", "~Insert", "^!F8", "+Delete"])
def test_PlainKeysWithExactModifiersAreSupported(name):
    assert SystemHotkeys.Supported(ParseHotkey(name))


@pytest.mark.parametrize("name", ["~Tab & 1", "Insert up", "*Insert", "XButton1", "WheelUp"])
def test_CombosReleasesWildcardsAndMouseAreNot(name):
    assert not SystemHotkeys.Supported(ParseHotkey(name))


@pytest.fixture
def postHotkey(monkeypatch):
    # SendInput needs an interactive desktop. Keep the real registration and message loop,
    # then post the notification Windows would deliver to the registering thread.
    register = api.RegisterHotKey
    registrations = []

    def Record(window, hotkeyId, modifiers, vk):
        accepted = register(window, hotkeyId, modifiers, vk)
        if accepted:
            registrations.append((api.GetCurrentThreadId(), hotkeyId, modifiers, vk))
        return accepted

    monkeypatch.setattr(api, "RegisterHotKey", Record)

    def Post():
        threadId, hotkeyId, modifiers, vk = registrations[-1]
        assert modifiers == TEST_MODIFIERS | SystemHotkeys.MOD_NOREPEAT
        assert vk == VK_F24
        assert api.PostThreadMessageW(threadId, SystemHotkeys.WM_HOTKEY, hotkeyId, (vk << 16) | TEST_MODIFIERS)

    return Post


def _CanClaimHotkey():
    # Probe from the test thread, separate from the system hotkey thread.
    if not api.RegisterHotKey(None, 1, TEST_MODIFIERS, VK_F24):
        return False
    assert api.UnregisterHotKey(None, 1)
    return True


@windowsOnly
def test_PanicHotkeyFiresOnItsOwnThreadWhileSuspended(postHotkey):
    fired = threading.Event()
    threads = []

    def OnPress(_name):
        threads.append(threading.current_thread().name)
        fired.set()

    Hotkeys.Hotkey(TEST_HOTKEY, OnPress, "Panic")
    Suspend(True)
    try:
        postHotkey()
        assert fired.wait(FIRE_TIMEOUT_S)
        assert threads == [f"hotkey {TEST_HOTKEY}"]
    finally:
        Suspend(False)
        Hotkeys.ClearHotkeys()


@windowsOnly
def test_PanicHotkeySwitchedOffGivesTheKeyBackUntilSwitchedOn(postHotkey):
    fired = threading.Event()
    Hotkeys.Hotkey(TEST_HOTKEY, lambda _name: fired.set(), "Panic")
    try:
        assert not _CanClaimHotkey()
        Hotkeys.Hotkey(TEST_HOTKEY, None, "Off")
        assert _CanClaimHotkey()

        Hotkeys.Hotkey(TEST_HOTKEY, None, "On")
        assert not _CanClaimHotkey()
        postHotkey()
        assert fired.wait(FIRE_TIMEOUT_S)
    finally:
        Hotkeys.ClearHotkeys()


@windowsOnly
def test_ClearHotkeysFreesTheKeyForAnotherRegistration():
    Hotkeys.Hotkey(TEST_HOTKEY, lambda _name: None, "Panic")
    Hotkeys.ClearHotkeys()
    assert SystemHotkeys.Register(ParseHotkey(TEST_HOTKEY), lambda: None)
    SystemHotkeys.UnregisterAll()

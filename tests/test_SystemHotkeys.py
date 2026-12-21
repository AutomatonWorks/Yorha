import sys
import threading

import pytest

from yorha import Suspend
from yorha.keyboard import Hotkeys, SystemHotkeys
from yorha.keyboard import Input as ahk_input
from yorha.keyboard.HotkeyMatcher import ParseHotkey

windowsOnly = pytest.mark.skipif(sys.platform != "win32", reason="needs RegisterHotKey")
# a combo no keyboard has, so the test never steals a key somebody uses
TEST_HOTKEY = "^!+F24"
FIRE_TIMEOUT_S = 2.0
NO_FIRE_WAIT_S = 0.5


@pytest.mark.parametrize("name", ["Insert", "~Insert", "^!F8", "+Delete"])
def test_PlainKeysWithExactModifiersAreSupported(name):
    assert SystemHotkeys.Supported(ParseHotkey(name))


@pytest.mark.parametrize("name", ["~Tab & 1", "Insert up", "*Insert", "XButton1", "WheelUp"])
def test_CombosReleasesWildcardsAndMouseAreNot(name):
    assert not SystemHotkeys.Supported(ParseHotkey(name))


@windowsOnly
def test_PanicHotkeyFiresOnItsOwnThreadWhileSuspended():
    fired = threading.Event()
    threads = []

    def OnPress(_name):
        threads.append(threading.current_thread().name)
        fired.set()

    Hotkeys.Hotkey(TEST_HOTKEY, OnPress, "Panic")
    Suspend(True)
    try:
        ahk_input.Send("^!+{F24}")
        assert fired.wait(FIRE_TIMEOUT_S)
        assert threads == [f"hotkey {TEST_HOTKEY}"]
    finally:
        Suspend(False)
        Hotkeys.ClearHotkeys()


@windowsOnly
def test_PanicHotkeySwitchedOffGivesTheKeyBackUntilSwitchedOn():
    fired = threading.Event()
    Hotkeys.Hotkey(TEST_HOTKEY, lambda _name: fired.set(), "Panic")
    try:
        Hotkeys.Hotkey(TEST_HOTKEY, None, "Off")
        ahk_input.Send("^!+{F24}")
        assert not fired.wait(NO_FIRE_WAIT_S)

        Hotkeys.Hotkey(TEST_HOTKEY, None, "On")
        ahk_input.Send("^!+{F24}")
        assert fired.wait(FIRE_TIMEOUT_S)
    finally:
        Hotkeys.ClearHotkeys()


@windowsOnly
def test_ClearHotkeysFreesTheKeyForAnotherRegistration():
    Hotkeys.Hotkey(TEST_HOTKEY, lambda _name: None, "Panic")
    Hotkeys.ClearHotkeys()
    assert SystemHotkeys.Register(ParseHotkey(TEST_HOTKEY), lambda: None)
    SystemHotkeys.UnregisterAll()

import ctypes
import sys
from ctypes import wintypes

import pytest

from yorha import (
    MonitorGet,
    MonitorGetCount,
    MonitorGetPrimary,
    MouseGetPos,
    TargetError,
    WinExist,
    WinGetClientPos,
    WinGetPos,
    WinGetStyle,
    WinSetStyle,
)
from yorha import Win32Api as api
from yorha.pointer import Coordinates
from yorha.windows.Window import ParseWinTitle, WinCriteria, WindowMatches

windowsOnly = pytest.mark.skipif(sys.platform != "win32", reason="needs real Windows windows")


def test_ParseActiveAndHwnd():
    assert ParseWinTitle("A") == WinCriteria(active=True)
    assert ParseWinTitle(0x1234) == WinCriteria(hwnd=0x1234, pureHwnd=True)


def test_ParseTitleWithCriteria():
    criteria = ParseWinTitle("Zenless Zone Zero ahk_exe ZenlessZoneZero.exe")
    assert (criteria.title, criteria.exe) == ("Zenless Zone Zero", "ZenlessZoneZero.exe")
    assert ParseWinTitle("ahk_pid 42").pid == 42
    assert ParseWinTitle("ahk_id 0x10").hwnd == 0x10
    assert ParseWinTitle("ahk_class Notepad").windowClass == "Notepad"


def test_PlainTitleKeepsItsSpaces():
    assert ParseWinTitle(" Title ").title == " Title "


def test_MatchIsContainsAndCaseSensitive():
    criteria = ParseWinTitle("Zone")
    assert WindowMatches(criteria, 1, "Zenless Zone Zero", "", 0, "")
    assert not WindowMatches(criteria, 1, "zenless zone zero", "", 0, "")


def test_ExeMatchesNameCaseInsensitivelyOrFullPath():
    path = "path\\to\\ZenlessZoneZero.exe"
    assert WindowMatches(ParseWinTitle("ahk_exe zenlesszonezero.exe"), 1, "", "", 7, path)
    assert WindowMatches(ParseWinTitle("ahk_exe " + path), 1, "", "", 7, path)
    assert not WindowMatches(ParseWinTitle("ahk_exe other.exe"), 1, "", "", 7, path)
    assert not WindowMatches(ParseWinTitle("ahk_pid 8"), 1, "", "", 7, path)


@windowsOnly
def test_ANewStyleRedrawsTheFrameAtOnce():
    WS_CAPTION, WS_POPUP = 0x00C00000, 0x80000000
    createWindow = ctypes.WinDLL("user32").CreateWindowExW
    createWindow.restype = wintypes.HWND
    # hidden: it has no WS_VISIBLE
    hwnd = createWindow(0, "Static", "", wintypes.DWORD(WS_POPUP), 10, 20, 400, 300, None, None, None, None)
    try:
        assert WinGetClientPos(hwnd) == (10, 20, 400, 300)
        WinSetStyle(WS_CAPTION, hwnd)
        assert (WinGetStyle(hwnd) & WS_CAPTION) == WS_CAPTION
        assert WinGetPos(hwnd) == (10, 20, 400, 300)
        assert WinGetClientPos(hwnd)[3] < 300
    finally:
        ctypes.WinDLL("user32").DestroyWindow(wintypes.HWND(hwnd))


@windowsOnly
def test_ActiveWindowAndMonitorOnThisMachine(monkeypatch):
    SM_CMONITORS = 80
    foreground = api.GetForegroundWindow()
    assert foreground != 0
    assert WinExist("A") == foreground
    assert MonitorGetCount() == api.GetSystemMetrics(SM_CMONITORS)
    left, top, right, bottom = MonitorGet(MonitorGetPrimary())
    assert (right - left, bottom - top) == (api.GetSystemMetrics(0), api.GetSystemMetrics(1))
    monkeypatch.setattr(Coordinates, "_modes", {**Coordinates._modes, "mouse": Coordinates.SCREEN})
    point = wintypes.POINT()
    api.GetCursorPos(ctypes.byref(point))
    assert MouseGetPos() == (point.x, point.y)


@windowsOnly
def test_MonitorsFollowEnumDisplayMonitorsOrder():
    rects = []

    def Collect(_handle, _hdc, rect, _param):
        bounds = rect.contents
        rects.append((bounds.left, bounds.top, bounds.right, bounds.bottom))
        return True

    api.EnumDisplayMonitors(None, None, api.MONITORENUMPROC(Collect), 0)
    assert [MonitorGet(n) for n in range(1, MonitorGetCount() + 1)] == rects
    primary = MonitorGet(MonitorGetPrimary())
    assert (primary[0], primary[1]) == (0, 0)
    assert MonitorGet() == primary


@windowsOnly
def test_MissingWindowRaisesTargetError():
    with pytest.raises(TargetError):
        WinGetPos("no window has this title 9f3c1e ahk_exe nothing-9f3c1e.exe")
    with pytest.raises(ValueError):
        MonitorGet(99)

from yorha.Errors import TargetError
from yorha.keyboard.HotkeyContext import (
    PriorHotkey,
    PriorKey,
    ThisHotkey,
    TimeIdle,
    TimeIdleKeyboard,
    TimeIdleMouse,
    TimeIdlePhysical,
    TimeSincePriorHotkey,
    TimeSinceThisHotkey,
)
from yorha.keyboard.Hotkeys import ClearHotkeys, HookDropped, Hotkey, SetSuspendExempt, Start, Stop, Suspend, Suspended
from yorha.keyboard.Input import (
    ReleaseHeldInputs,
    Send,
    SendEvent,
    SendInput,
    SendLevel,
    SendMode,
    SendPlay,
    SendText,
    SetKeyDelay,
    SetMouseDelay,
)
from yorha.keyboard.InputCapture import InputHook
from yorha.keyboard.KeyCodes import GetKeyName, GetKeySC, GetKeyVK
from yorha.keyboard.KeyState import GetKeyState, KeyWait
from yorha.Navigation import (
    BackToScreen,
    ClickUntil,
    ClickWhile,
    IsInScreen,
    OpenByKey,
    ScreenNavError,
    SendKeyUntil,
    WaitGone,
    WaitSettled,
)
from yorha.pointer.Coordinates import CoordMode, CoordModeMouse, CoordModePixel
from yorha.pointer.Mouse import (
    Click,
    MouseClick,
    MouseClickDrag,
    MouseEventMove,
    MouseGetPos,
    MouseMove,
    PixelTarget,
    SetDefaultMouseSpeed,
    SetMouseCurvedMotion,
)
from yorha.scheduling.Threads import (
    Checkpoint,
    ClearStop,
    IsMacroThread,
    IsPaused,
    MacroStopped,
    MarkMacroThread,
    RequestStop,
    SetPaused,
    StopRequested,
    WaitEvent,
)
from yorha.scheduling.Timers import ClearMacroTimers, SetTimer, SetTimerOnOwnThread
from yorha.scheduling.Timing import ANow, DateAdd, DateDiff, FormatTime, ParseTimestamp, Random, Sleep, TickCount
from yorha.vision.Geometry import AspectRatio, Position, Resolution
from yorha.vision.OffsetDef import OffsetDef
from yorha.vision.PixelGroup import AllOf, AnyOf
from yorha.windows.Control import ControlClick, ControlSend, ControlSendText, SetControlDelay
from yorha.windows.Process import (
    IsAdmin,
    ProcessClose,
    ProcessExist,
    ProcessStartTimeMs,
    RelaunchAsAdmin,
    RelaunchOverlapped,
    Run,
    RunWait,
    WaitForReplacedProcess,
)
from yorha.windows.ToolTip import ToolTip
from yorha.windows.Window import (
    ClientToScreen,
    DetectHiddenWindows,
    EnsureDpiAwareness,
    MonitorGet,
    MonitorGetCount,
    MonitorGetPrimary,
    MonitorGetWorkArea,
    ScreenHeight,
    ScreenToClient,
    ScreenWidth,
    SetWinDelay,
    WinActivate,
    WinActive,
    WinExist,
    WinGetClientPos,
    WinGetMinMax,
    WinGetPid,
    WinGetPos,
    WinGetStyle,
    WinGetTitle,
    WinMinimize,
    WinMove,
    WinSetStyle,
    WinWaitActive,
)


def __getattr__(name):
    # Input-only applications need no capture backend at startup.
    if name in {"ScreenSnapshot", "PixelSearch", "PixelGetColor", "ImageSearch"}:
        from yorha.vision.Capture import ScreenSnapshot
        value = ScreenSnapshot if name == "ScreenSnapshot" else getattr(ScreenSnapshot, name)
    elif name in {"PixelColor", "PixelColorArea", "PixelDef"}:
        from yorha.vision.PixelColor import PixelColor
        from yorha.vision.PixelColorArea import PixelColorArea
        from yorha.vision.PixelDef import PixelDef
        value = {"PixelColor": PixelColor, "PixelColorArea": PixelColorArea, "PixelDef": PixelDef}[name]
    else:
        raise AttributeError(name)
    globals()[name] = value
    return value


__all__ = [
    "AllOf", "AnyOf", "AspectRatio", "BackToScreen", "ClickUntil", "ClickWhile", "ImageSearch", "IsInScreen",
    "OffsetDef", "OpenByKey", "PixelColor", "PixelColorArea", "PixelDef", "PixelGetColor", "PixelSearch", "PixelTarget", "Position", "Resolution",
    "ScreenNavError", "ScreenSnapshot", "SendKeyUntil", "WaitGone", "WaitSettled",
    "MacroStopped", "TargetError",
    "ANow", "Checkpoint", "ClearStop", "ClientToScreen", "DateAdd", "DateDiff", "DetectHiddenWindows",
    "ClearHotkeys", "EnsureDpiAwareness", "FormatTime", "GetKeyState", "HookDropped", "Hotkey",
    "IsAdmin", "IsMacroThread", "IsPaused", "MarkMacroThread",
    "MonitorGet", "MonitorGetCount", "MonitorGetPrimary", "MonitorGetWorkArea", "MouseClick",
    "MouseEventMove", "MouseGetPos", "MouseMove", "ParseTimestamp", "ProcessClose", "ProcessExist",
    "ProcessStartTimeMs", "Random", "RelaunchOverlapped", "ReleaseHeldInputs", "WaitForReplacedProcess", "RelaunchAsAdmin", "RequestStop", "Run", "RunWait", "ScreenHeight",
    "ScreenToClient", "ScreenWidth", "Send", "SetDefaultMouseSpeed", "SetKeyDelay", "SetMouseCurvedMotion", "SetMouseDelay", "SetPaused",
    "SetSuspendExempt", "ClearMacroTimers", "SetTimer", "SetTimerOnOwnThread", "SetWinDelay", "Sleep", "Start", "Stop", "StopRequested", "Suspend",
    "Suspended", "TickCount", "ToolTip", "WaitEvent", "WinActivate", "WinActive", "WinExist", "WinGetClientPos",
    "WinGetMinMax", "WinGetPid", "WinGetPos", "WinGetStyle", "WinGetTitle", "WinMinimize", "WinMove",
    "WinSetStyle", "WinWaitActive",
    "Click", "ControlClick", "ControlSend", "ControlSendText", "CoordMode", "CoordModeMouse", "CoordModePixel",
    "GetKeyName", "GetKeySC", "GetKeyVK", "InputHook", "KeyWait", "MouseClickDrag", "PriorHotkey", "PriorKey",
    "SendEvent", "SendInput", "SendLevel", "SendMode", "SendPlay", "SendText", "SetControlDelay", "ThisHotkey",
    "TimeIdle", "TimeIdleKeyboard", "TimeIdleMouse", "TimeIdlePhysical", "TimeSincePriorHotkey",
    "TimeSinceThisHotkey",
]

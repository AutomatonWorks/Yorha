"""Screen conditions and input retries. Timeouts are milliseconds."""

from yorha.keyboard.Input import Send
from yorha.pointer.Mouse import Click, PixelTarget
from yorha.scheduling.Threads import Checkpoint
from yorha.scheduling.Timing import Sleep, TickCount


class ScreenNavError(RuntimeError):
    pass


def ScreenOf(pixels):
    from yorha.vision.PixelGroup import AllOf
    return AllOf(*pixels) if isinstance(pixels, (list, tuple)) else pixels


def ScreenName(pixels) -> str:
    screen = ScreenOf(pixels)
    return getattr(screen, "name", getattr(screen, "_name", type(screen).__name__))


def IsInScreen(pixels, delay: int = 1250, variation: int = 0, log=None):
    if log is None:
        log = True
    return ScreenOf(pixels).Wait(delay, variation, log)


# How long a screen is given to finish drawing after its pixels show, before it is clicked
SETTLE_MS = 100
# Generous waits for slow PCs: a menu or button showing up, and a loading screen ending
UI_TIMEOUT_MS = 5000
LOAD_TIMEOUT_MS = 30000
# A screen that shows sooner than this after an Esc was not opened by it (the fastest real one takes about 200)
LATE_ESC_MS = 150
# How long that Esc is given to leave the screen again
LATE_ESC_SETTLE_MS = 500
# The wait after each further Esc then: with the same short one, the next Esc comes just as late again
AFTER_LATE_ESC_MS = 1500


# Waits for `pixels` with a generous `timeout` for loads and slow PCs, then lets the screen settle.
# Use it instead of a fixed Sleep: it goes on as soon as the screen shows.
def WaitSettled(pixels, timeout: int, variation: int = 0) -> bool:
    if not IsInScreen(pixels, timeout, variation):
        return False
    Sleep(SETTLE_MS)
    return True


# Waits until `pixels` is no longer on screen; False when it is still there after `timeout`. For a load that
# starts a moment after its key: the old screen lingers, and waiting for the next one right away would match it.
def WaitGone(pixels, timeout: int, variation: int = 0) -> bool:
    screen = ScreenOf(pixels)
    start = TickCount()
    while screen.Wait(1, variation, False):
        Checkpoint()
        if (TickCount() - start) >= timeout:
            return False
    return True


def SendKey(key):
    Send("{" + key + "}")


def SendKeyUntil(key, waitPixel, waitMs=3000, attempts=3, variation=0, *, sendKey=SendKey):
    for _ in range(attempts):
        Checkpoint()
        sendKey(key)
        if IsInScreen(waitPixel, waitMs, variation):
            return True
    return False


def _ClickTarget(target, variation, click):
    if isinstance(target, PixelTarget):
        if click is None:
            Click(target, variation=variation)
        elif coords := target.ResolveClick(1, variation):
            click(coords)
    elif click is not None:
        click(target)
    else:
        Click(*target)


def ClickUntil(clickPixel, waitPixel, delay=300, variation=0, timeout=5000, *, click=None, raiseOnTimeout=True):
    """Retry a fresh target lookup until the destination appears, even if the source disappears."""
    deadline = TickCount() + timeout
    while TickCount() < deadline:
        Checkpoint()
        _ClickTarget(clickPixel, variation, click)
        remaining = max(1, deadline - TickCount())
        if IsInScreen(waitPixel, min(max(1, delay), remaining), variation):
            return True
    if raiseOnTimeout:
        raise RuntimeError(f"Could not reach {ScreenName(waitPixel)} within {timeout} ms")
    return False


def ClickWhile(clickPixel, whilePixel, delay=300, variation=0, timeout=5000,
               clickDelay=0, settleMs=0, *, click=None, retryMs=0):
    """With retryMs, stop as soon as the condition clears after a click."""
    deadline = TickCount() + timeout
    while IsInScreen(whilePixel, max(1, min(delay, deadline - TickCount())), variation):
        Checkpoint()
        if TickCount() >= deadline:
            raise RuntimeError(f"{ScreenName(whilePixel)} still present after {timeout} ms")
        if clickDelay:
            Sleep(clickDelay)
        _ClickTarget(clickPixel, variation, click)
        if settleMs:
            Sleep(settleMs)
        if retryMs and WaitGone(whilePixel, min(retryMs, max(1, deadline - TickCount())), variation):
            break
    return True


# Presses Esc until `pixels` is on screen (`variation` applies to `pixels` only). Reaching `overshoot` (the screen Esc leads out to) reopens `pixels` with `reopenKey`.
def BackToScreen(pixels, loops: int = 10, delay: int = 500, sleepMs: int = 400, overshoot="", reopenKey: str = "",
                   variation: int = 0, *, sendKey=SendKey) -> bool:
    if IsInScreen(pixels, 100, variation):
        return True
    for _ in range(loops):
        if (overshoot != "") and IsInScreen(overshoot, 50):
            if reopenKey == "":
                raise ScreenNavError(f"Went past {ScreenName(pixels)} into {ScreenName(overshoot)}")
            return OpenByKey(reopenKey, pixels, overshoot, 5000, 50, 50, 0, variation, sendKey=sendKey)
        pressedAt = TickCount()
        sendKey("Esc")
        Sleep(sleepMs)
        if not IsInScreen(pixels, delay, variation):
            continue
        if (TickCount() - pressedAt) >= LATE_ESC_MS:
            return True
        # Too soon to come from this Esc: `pixels` was loading by itself and the Esc may be leaving it again
        Sleep(LATE_ESC_SETTLE_MS)
        if IsInScreen(pixels, 100, variation):
            return True
        delay = max(delay, AFTER_LATE_ESC_MS)
    raise ScreenNavError(f"Couldn't get back to {ScreenName(pixels)}")


# Presses `key` from the `from_` screen and waits for `pixels`. Does nothing when `pixels` is already on screen.
# checkMs is the already-open check, fromMs the wait for `from_`, timeout the wait after each of the `attempts` presses
# (the game drops keys right after a load).
def OpenByKey(key: str, pixels, from_, timeout: int = 5000, checkMs: int = 50, fromMs: int = 50, settleMs: int = 0,
                variation: int = 0, attempts: int = 3, *, sendKey=SendKey) -> bool:
    if IsInScreen(pixels, checkMs, variation):
        return True
    if not IsInScreen(from_, fromMs):
        raise ScreenNavError(f"Can't open {ScreenName(pixels)} from here")
    if not SendKeyUntil(key, pixels, timeout, attempts, variation, sendKey=sendKey):
        raise ScreenNavError(f"Couldn't open {ScreenName(pixels)}")
    Sleep(settleMs)
    return True

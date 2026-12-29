import itertools
import threading
import time

import pytest

from yorha import ClearStop, MacroStopped, MarkMacroThread, RequestStop, SetPaused, SetTimer, SetTimerOnOwnThread, Sleep

WAIT_S = 3.0
PERIOD_MS = 20


def _Counter():
    calls = []

    def Tick():
        calls.append(time.monotonic())

    return Tick, calls


def _SentinelAfter(delayMs):
    """Runs after every timer due before it."""
    fired = threading.Event()

    def Sentinel():
        fired.set()

    SetTimer(Sentinel, -delayMs)
    return fired


def test_NegativePeriodRunsOnce():
    tick, calls = _Counter()
    SetTimer(tick, -PERIOD_MS)
    assert _SentinelAfter(5 * PERIOD_MS).wait(WAIT_S)
    assert len(calls) == 1


def test_PositivePeriodRepeatsUntilDeleted():
    calls = []
    reached = threading.Event()
    wanted = 5

    def Tick():
        calls.append(time.monotonic())
        if len(calls) == wanted:
            SetTimer(Tick, 0)
            reached.set()

    SetTimer(Tick, PERIOD_MS)
    assert reached.wait(WAIT_S)
    assert _SentinelAfter(5 * PERIOD_MS).wait(WAIT_S)
    assert len(calls) == wanted
    gaps = [later - earlier for earlier, later in itertools.pairwise(calls)]
    assert min(gaps) >= (PERIOD_MS * 0.75) / 1000


def test_DeleteBeforeItFires():
    tick, calls = _Counter()
    SetTimer(tick, -50)
    SetTimer(tick, 0)
    assert _SentinelAfter(100).wait(WAIT_S)
    assert calls == []


def test_RaisingCallbackKeepsItsTimer(caplog):
    calls = []
    twice = threading.Event()

    def Boom():
        calls.append(1)
        if len(calls) >= 2:
            twice.set()
        raise RuntimeError("boom")

    SetTimer(Boom, PERIOD_MS)
    assert twice.wait(WAIT_S)
    SetTimer(Boom, 0)
    assert "boom" in caplog.text


def _RunMacro(body) -> list[object]:
    outcome: list[object] = []

    def Target():
        MarkMacroThread()
        try:
            body()
            outcome.append("done")
        except MacroStopped:
            outcome.append("stopped")

    thread = threading.Thread(target=Target)
    thread.start()
    return outcome, thread


@pytest.fixture
def cleanStop():
    yield
    SetPaused(False)
    ClearStop()


def test_SleepRaisesMacroStoppedAfterAStop(cleanStop):
    sleeping = threading.Event()

    def Body():
        sleeping.set()
        Sleep(5000)

    outcome, thread = _RunMacro(Body)
    assert sleeping.wait(WAIT_S)
    RequestStop()
    thread.join(1)
    assert outcome == ["stopped"]


def test_SleepHoldsWhilePaused(cleanStop):
    SetPaused(True)
    outcome, thread = _RunMacro(lambda: Sleep(10))
    time.sleep(0.2)
    assert outcome == []
    SetPaused(False)
    thread.join(1)
    assert outcome == ["done"]


def test_ATimerTheMacroSetsRunsApartAndAStopInterruptsIt():
    started = threading.Event()
    ended = threading.Event()
    seen = {}

    def rotation():
        seen["thread"] = threading.current_thread().name
        started.set()
        try:
            Sleep(5000)
            seen["finished"] = True
        except MacroStopped:
            seen["stopped"] = True
            raise
        finally:
            ended.set()

    def Macro():
        MarkMacroThread()
        SetTimer(rotation, -1)

    ClearStop()
    setter = threading.Thread(target=Macro)
    setter.start()
    setter.join()
    assert started.wait(WAIT_S)
    RequestStop()
    assert ended.wait(WAIT_S)
    ClearStop()
    assert seen["thread"] == "macro-timers"
    assert seen["stopped"] is True
    assert "finished" not in seen


def test_OwnThreadTimerKeepsTickingWhileTheSharedThreadIsBusy():
    calls = []
    names = []
    release = threading.Event()
    slowEntered = threading.Event()
    slowEnded = threading.Event()
    reached = threading.Event()
    wanted = 5

    def Slow():
        slowEntered.set()
        release.wait(2 * WAIT_S)
        slowEnded.set()

    def Own():
        names.append(threading.current_thread().name)
        calls.append(time.monotonic())
        if len(calls) == wanted:
            SetTimer(Own, 0)
            reached.set()

    SetTimer(Slow, -1)
    assert slowEntered.wait(WAIT_S)
    SetTimerOnOwnThread(Own, PERIOD_MS, "test-own")
    ticked = reached.wait(WAIT_S)
    stillBusy = not slowEnded.is_set()
    release.set()
    assert ticked
    assert stillBusy
    assert _SentinelAfter(5 * PERIOD_MS).wait(WAIT_S)
    assert len(calls) == wanted
    assert set(names) == {"test-own"}


def _ThreadsNamed(name):
    return [thread for thread in threading.enumerate() if thread.name == name]


def _WaitUntil(check):
    deadline = time.monotonic() + WAIT_S
    while (not check()) and (time.monotonic() < deadline):
        time.sleep(0.01)
    return check()


def test_ACancelledOwnThreadTimerEndsItsThreadAndCanBeSetAgain():
    tick, calls = _Counter()
    for _ in range(3):
        before = len(calls)
        SetTimerOnOwnThread(tick, PERIOD_MS, "test-cancelled")
        assert _WaitUntil(lambda before=before: len(calls) > before)
        assert len(_ThreadsNamed("test-cancelled")) == 1
        SetTimer(tick, 0)
        assert _WaitUntil(lambda: not _ThreadsNamed("test-cancelled"))


def test_AnOwnThreadTimerWithNoPeriodIsCancelled():
    tick, calls = _Counter()
    SetTimerOnOwnThread(tick, 10_000, "test-zero")
    SetTimerOnOwnThread(tick, 0, "test-zero")
    assert _WaitUntil(lambda: not _ThreadsNamed("test-zero"))
    assert calls == []

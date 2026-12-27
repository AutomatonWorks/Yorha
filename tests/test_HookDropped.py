import pytest

from yorha.keyboard import HookPing, Hotkeys


class FakeSystem:
    def __init__(self) -> None:
        self.lastInput = 0
        self.posted = []
        self.sent = []
        self.living = set()
        self.reaches = True

    def GetLastInputInfo(self, infoRef) -> int:
        infoRef._obj.dwTime = self.lastInput
        return 1

    def GetTickCount(self) -> int:
        return self.lastInput + 100

    def SendInput(self, count, events, size) -> int:
        self.sent.append(count)
        if self.reaches:
            self.lastInput += 100
            for device in self.living:
                HookPing.Answer(device, HookPing.PING_MARK)
        return count


@pytest.fixture
def system(monkeypatch):
    fake = FakeSystem()
    for name in ("GetLastInputInfo", "GetTickCount", "SendInput"):
        monkeypatch.setattr(HookPing.api, name, getattr(fake, name))
    monkeypatch.setattr(Hotkeys.api, "PostThreadMessageW", lambda *args: fake.posted.append(args[1]))
    monkeypatch.setitem(Hotkeys._hook, "mouse", 1)
    monkeypatch.setitem(Hotkeys._hook, "thread_id", 1)
    monkeypatch.setattr(Hotkeys, "_lastEvent", [10_000])
    monkeypatch.setattr(Hotkeys, "_suspect", [None])
    return fake


def test_InputTheHooksSawIsNoDrop(system):
    system.lastInput = 10_000
    assert not Hotkeys.HookDropped()


def test_ALoneUnseenInputIsNoDrop(system):
    system.lastInput = 20_000
    for _ in range(10):
        assert not Hotkeys.HookDropped()
    assert system.posted == []


def test_LoneUnseenInputsFarApartAreNoDrop(system):
    for tick in (20_000, 70_000, 120_000):
        system.lastInput = tick
        assert not Hotkeys.HookDropped()


def SeeUnseenInputTwice(system, trace=lambda message: None) -> bool:
    system.lastInput = 20_000
    assert not Hotkeys.HookDropped()
    system.lastInput = 21_000
    return Hotkeys.HookDropped(trace)


@pytest.mark.parametrize("living", [set(), {"keyboard"}, {"mouse"}], ids=["both-gone", "mouse-gone", "keyboard-gone"])
def test_AHookThatMissesThePingIsReinstalled(system, living):
    system.living = living
    assert SeeUnseenInputTwice(system)
    assert system.posted == [Hotkeys.WM_APP_REINSTALL]


def test_UnseenInputWithLivingHooksIsNoDrop(system):
    system.living = {"keyboard", "mouse"}
    traced = []
    assert not SeeUnseenInputTwice(system, traced.append)
    assert traced == ["Input the hooks did not see, but they answer"]
    assert len(system.sent) == 1
    assert system.posted == []


def test_APingWindowsLetsNowhereProvesNothing(system):
    system.reaches = False
    traced = []
    assert not SeeUnseenInputTwice(system, traced.append)
    assert traced == ["Input the hooks did not see, and Windows let no test input through"]
    assert len(system.sent) == 1
    assert system.posted == []


def test_APingOfAnotherProcessIsNotOurs():
    assert not HookPing.Answer("mouse", HookPing.PING_MARK ^ 1)


def test_TheHooksSeeingInputAgainClearsTheSuspect(system):
    system.lastInput = 20_000
    assert not Hotkeys.HookDropped()
    Hotkeys._lastEvent[0] = 20_500
    system.lastInput = 20_500
    assert not Hotkeys.HookDropped()
    system.lastInput = 23_000
    assert not Hotkeys.HookDropped()

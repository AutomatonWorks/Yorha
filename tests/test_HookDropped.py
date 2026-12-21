import pytest

from yorha.keyboard import Hotkeys


class FakeSystem:
    def __init__(self) -> None:
        self.lastInput = 0
        self.posted = []

    def GetLastInputInfo(self, infoRef) -> int:
        infoRef._obj.dwTime = self.lastInput
        return 1


@pytest.fixture
def system(monkeypatch):
    fake = FakeSystem()
    monkeypatch.setattr(Hotkeys, "_user32", fake, raising=False)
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


def test_MoreUnseenInputSoonAfterIsADropAndReinstalls(system):
    system.lastInput = 20_000
    assert not Hotkeys.HookDropped()
    system.lastInput = 21_000
    assert Hotkeys.HookDropped()
    assert system.posted == [Hotkeys.WM_APP_REINSTALL]


def test_TheHooksSeeingInputAgainClearsTheSuspect(system):
    system.lastInput = 20_000
    assert not Hotkeys.HookDropped()
    Hotkeys._lastEvent[0] = 20_500
    system.lastInput = 20_500
    assert not Hotkeys.HookDropped()
    system.lastInput = 23_000
    assert not Hotkeys.HookDropped()

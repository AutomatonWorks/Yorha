"""Going back with Esc while the wanted screen is loading by itself."""

import pytest

from yorha import Navigation

ESC_TAKES_MS = 200


class FakeGame:
    """The world finishes loading at `loadedAt`; from then on every Esc toggles the menu over it."""

    def __init__(self, loadedAt: int) -> None:
        self.now = 0
        self.loadedAt = loadedAt
        self.toggles = []

    def SendKey(self, _key) -> None:
        self.now += 30
        if self.now >= self.loadedAt:
            self.toggles.append(self.now + ESC_TAKES_MS)

    def Sleep(self, ms) -> None:
        self.now += ms

    def InWorld(self) -> bool:
        return (self.now >= self.loadedAt) and (sum(at <= self.now for at in self.toggles) % 2 == 0)

    def IsInScreen(self, _pixels, delay=1250, *_args) -> bool:
        end = self.now + delay
        while not self.InWorld():
            if self.now >= end:
                return False
            self.now += 1
        return True


class SlowMenuGame(FakeGame):
    """Starts in a menu that takes `closeMs` to close; one just opened ignores Esc for `deafMs`."""

    def __init__(self, closeMs: int, deafMs: int) -> None:
        super().__init__(0)
        self.closeMs = closeMs
        self.deafMs = deafMs
        self.menuSince = -deafMs
        self.worldSince = None

    def SendKey(self, _key) -> None:
        self.now += 30
        if self.InWorld():
            self.menuSince = self.now + ESC_TAKES_MS
            self.worldSince = None
        elif (self.worldSince is None) and (self.now >= (self.menuSince + self.deafMs)):
            self.worldSince = self.now + self.closeMs
            self.menuSince = 0

    def InWorld(self) -> bool:
        if self.worldSince is None:
            return self.now < self.menuSince
        return self.now >= self.worldSince


@pytest.fixture
def play(monkeypatch):
    def Play(loadedAt: int = 0, game=None) -> FakeGame:
        game = game or FakeGame(loadedAt)
        monkeypatch.setattr(Navigation, "IsInScreen", game.IsInScreen)
        monkeypatch.setattr(Navigation, "Sleep", game.Sleep)
        monkeypatch.setattr(Navigation, "TickCount", lambda: game.now)
        return game

    return Play


def test_AnEscSentAsTheWorldLoadsDoesNotEndInTheMenu(play):
    # 100 ms check, then two Esc of 30 + 1400 ms: the third goes out at 2960
    game = play(loadedAt=2965)
    assert Navigation.BackToScreen("world", 10, 1400, 0, sendKey=game.SendKey)
    game.Sleep(1000)
    assert game.InWorld()
    assert len(game.toggles) == 2


def test_AWorldThatLoadsAfterTheEscGetsNoMoreKeys(play):
    game = play(loadedAt=600)
    assert Navigation.BackToScreen("world", 10, 1400, 0, sendKey=game.SendKey)
    assert game.now == 600
    assert not game.toggles


# Both games show the world just as the next Esc goes out, every time, as long as the wait stays 500 ms
@pytest.mark.parametrize(("closeMs", "deafMs"), [(515, 600), (1045, 0)])
def test_ALateEscIsNotRepeatedWithTheSameTiming(play, closeMs, deafMs):
    game = play(game=SlowMenuGame(closeMs, deafMs))
    assert Navigation.BackToScreen("world", 10, 500, 0, sendKey=game.SendKey)
    game.Sleep(1000)
    assert game.InWorld()

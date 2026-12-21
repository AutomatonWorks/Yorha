from unittest.mock import Mock

import pytest

from yorha import (
    AspectRatio,
    Click,
    ClickUntil,
    ClickWhile,
    PixelColor,
    PixelColorArea,
    PixelDef,
    Position,
    ScreenSnapshot,
)
from yorha.pointer import Mouse


@pytest.fixture
def clicks(monkeypatch):
    sent = []
    monkeypatch.setattr(Mouse, "ClickIn", lambda mode, *args: sent.append(args))
    monkeypatch.setattr(Mouse.Coordinates, "CoordModeMouse", lambda: "Client")
    return sent


def test_AhkAndFixedPointOptions(clicks):
    assert Click("20 30 Right") is None
    assert Click(20, 30, 2) is None
    assert Click(PixelColor("", 20, 30), "Right")
    assert clicks == [("20 30 Right",), (20, 30, 2), (20, 30, "Right")]


def test_MissingAreaDoesNotClickItsCenterOrCursor(clicks, monkeypatch):
    monkeypatch.setattr(ScreenSnapshot, "PixelSearch", lambda *args: None)
    assert not Click(PixelColorArea(0xFFFFFF, 10, 20, 80, 90))
    assert clicks == []


def test_ClickUntilFollowsMovingMatches(clicks, monkeypatch):
    monkeypatch.setattr(PixelDef, "ClientSize", staticmethod(lambda: (1920, 1080)))
    monkeypatch.setattr(ScreenSnapshot, "PixelSearch", Mock(side_effect=[(12, 24), (35, 40)]))
    source = PixelDef(0xFFFFFF, Position.F, AspectRatio.W, "button", {1080: [10, 20, 80, 90, 0]})
    destination = Mock()
    destination.Wait.side_effect = [False, True]
    assert ClickUntil(source, destination, 25)
    assert clicks == [(12, 24), (35, 40)]


def test_ClickWhileStopsWhenTheConditionClears(clicks):
    condition = Mock()
    condition.Wait.side_effect = [True, False]
    assert ClickWhile(PixelColor("", 50, 60), condition, retryMs=200)
    assert clicks == [(50, 60)]


def test_ExpiredDeadlineSendsNoInput(clicks):
    target = PixelColor("", 50, 60)
    assert not ClickUntil(target, target, timeout=0, raiseOnTimeout=False)
    with pytest.raises(RuntimeError):
        ClickUntil(target, target, timeout=0)
    assert clicks == []

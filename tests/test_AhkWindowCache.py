import pytest

from yorha.windows import Window


@pytest.fixture
def windows(monkeypatch):
    state = {"open": [101, 202], "walks": 0, "matching": {101, 202}}

    def TopLevel():
        state["walks"] += 1
        return list(state["open"])

    monkeypatch.setattr(Window, "_foundByTitle", {})
    monkeypatch.setattr(Window, "_TopLevelWindows", TopLevel)
    monkeypatch.setattr(Window, "_Candidate", lambda criteria, hwnd: hwnd in state["matching"])
    monkeypatch.setattr(Window.api, "IsWindow", lambda hwnd: hwnd in state["open"])
    return state


def test_ARepeatedLookupReusesTheWindowWithoutWalkingAgain(windows):
    assert Window._Find("ahk_pid 7") == 101
    assert Window._Find("ahk_pid 7") == 101
    assert windows["walks"] == 1


def test_AClosedWindowIsLookedUpAgain(windows):
    assert Window._Find("ahk_pid 7") == 101
    windows["open"] = [202]
    assert Window._Find("ahk_pid 7") == 202
    assert windows["walks"] == 2


def test_AWindowThatNoLongerMatchesIsLookedUpAgain(windows):
    assert Window._Find("ahk_pid 7") == 101
    windows["matching"] = {202}
    assert Window._Find("ahk_pid 7") == 202

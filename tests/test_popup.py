"""A pop-up that opens by itself swallows the hotkeys: Escape, then carry on (2026-12-11)."""

from unittest.mock import Mock

import pytest

from src.game_context import GameContext
from tests.test_bot_runner import session  # noqa: F401  (fixture)


@pytest.fixture
def game(session):  # noqa: F811
    s = session
    s.chat, s.user_input = True, 0.0
    s.keys = []

    def press(key):
        s.keys.append(key)
        s.chat = s.escape_works
    s.escape_works = True
    s.features.controls = Mock(press=press)
    s.runner.guard_game_focus = True
    s.runner.get_context = lambda: GameContext(observed_at=s.clock[0], focused=s.focused, turn_ready=True,
                                               chat_ready=s.chat, last_user_input=s.user_input)
    s.focused = True

    def run(seconds):
        for _ in range(round(seconds * 2)):
            s.clock[0] += 0.5
            s.runner.tick()
    s.run = run
    run(1)
    return s


def test_popup_is_closed_and_spells_resume_at_once(game):
    s = game
    s.chat = False
    for _ in range(3):
        s.runner.casting.casts.fail(s.clock[0])
    s.run(4)
    assert s.keys == []
    s.run(3)
    assert s.keys == ['escape'] and s.runner.escapes.count == 0
    assert not s.runner.popup_since
    assert s.runner.retry_spells.is_set() or not s.runner.casting.casts.paused
    s.run(60)
    assert s.keys == ['escape']


def test_chat_turned_off_gets_three_escapes_only(game):
    s = game
    s.escape_works = s.chat = False
    s.run(300)
    assert s.keys == ['escape'] * 3


def test_never_while_you_are_using_the_mac(game):
    s = game
    s.chat = False
    for _ in range(30):
        s.user_input = s.clock[0]
        s.run(2)
    assert s.keys == []


def test_never_when_the_chat_was_off_from_the_start_or_tibia_is_behind(game):
    s = game
    s.runner.chat_seen, s.chat = False, False
    s.run(60)
    assert s.keys == []
    s.runner.chat_seen, s.focused = True, False
    s.run(60)
    assert s.keys == []

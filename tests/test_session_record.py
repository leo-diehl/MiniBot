"""What the web interface is told about a session."""

import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from src.routine import carry_over
from src.session_record import live_session
from tests.test_bot_runner import session  # noqa: F401 (fixture)

REGION = {'left': 1, 'top': 2, 'width': 20, 'height': 12}


@pytest.fixture
def playing(session):  # noqa: F811
    """A bot whose mana and soul are whatever the test says, with wall time 1,000,000 s ahead of its clock."""
    s = session
    s.numbers = {'mana': 1000, 'soul': 100}
    s.values.update(rune_enabled=True, rune_mana_enabled=True, rune_mana_cost=985, mana_region=REGION, soul_region=REGION,
                    rune_soul_enabled=True, rune_soul_minimum=5, rune_soul_resume=100, rune_soul_mode='alternate',
                    rune_fallback_key='f6', rune_fallback_mana_cost=440)
    s.runner.record.wall = lambda: s.clock[0] + 1_000_000
    s.runner.record.track[0]['from'] = 1_000_100_000
    s.state = lambda waiting=None: live_session(s.runner, carry_over(s.values), waiting)

    def play(seconds):
        for _ in range(round(seconds * 2)):
            s.clock[0] += 0.5
            s.runner.tick()
    s.play = play
    with patch('src.screen_reader.read_region',
               side_effect=lambda region, font: (s.numbers[font], 'read', 1)):
        s.runner.tick()
        yield s


def test_a_cast_counts_once_the_game_took_it(playing):
    s = playing
    s.features.make_rune.assert_called_once_with('f5')
    state = s.state()
    assert (state['casts'], state['confirming'], state['mode']) == (0, True, 'running')
    s.numbers['mana'] = 15
    s.play(1)
    state = s.state()
    assert (state['casts'], state['runes'], state['manaSpent'], state['confirming']) == (1, 3, 985, False)
    assert state['now'] == 1_000_101_000 and state['castAt'] == 1_000_100_000


def test_low_soul_becomes_a_new_phase_with_its_reason(playing):
    s = playing
    s.numbers.update(mana=15, soul=4)
    s.play(3)
    state = s.state()
    assert (state['phase'], state['reason'], state['soul']) == ('low_soul', 'soul is low', 4)
    assert [(t['phase'], t['to'] is None) for t in state['track']] == [('runemaking', False), ('low_soul', True)]
    assert state['events'][0] == {'at': state['track'][1]['from'], 'text': 'Making runes → Low soul: soul is low', 'kind': 'phase'}
    assert state['enteredAt'] == state['track'][1]['from']


def test_routine_key_presses_are_logged_but_do_not_fill_what_happened(playing):
    s = playing
    assert any('pressed f5' in call.args[0] for call in s.runner.write_log.call_args_list)
    assert not any('pressed' in event['text'] for event in s.state()['events'])


def test_refused_casts_are_one_trouble_until_one_is_taken(playing):
    s = playing
    s.play(7)
    first = s.state()['trouble']
    assert first['title'] == 'The game refused the cast' and first['nextTry'] > first['since']
    assert s.state()['events'][0]['kind'] == 'incident'
    s.play(60 + 10)                     # retried after a minute, refused again
    second = s.state()['trouble']
    assert second['title'] == 'The game refused the cast 2 times' and second['since'] == first['since']
    s.runner.retry_spells.set()
    s.play(1)
    s.numbers['mana'] = 15
    s.play(1)
    assert s.state()['trouble'] is None


def test_soul_that_cannot_be_read_keeps_the_last_count(playing):
    s = playing
    s.numbers['soul'] = None
    s.play(2)
    state = s.state()
    assert not state['soulReadable'] and state['soul'] == 0
    assert state['soulSeen'] == {'value': 100, 'at': 1_000_100_000}
    assert state['readings']['soul'] is None


def test_how_long_a_condition_holds_is_told_by_the_rule_it_belongs_to(playing):
    s = playing
    s.values.update(boots_enabled=True, boots_soul_wait_enabled=True, boots_swap_enabled=False, boots_region=REGION)
    s.runner.boots.slot = Mock(worn=True, empty=False, fine=False, score=0, status='')
    s.numbers['soul'] = None
    s.play(5)
    assert s.state()['phase'] == 'winding_down'
    assert list(s.state()['held']) == ['wound_down_unreadable:0']


def test_waiting_for_the_front_is_not_the_same_as_another_wait(playing):
    s = playing
    s.runner.get_context = lambda: SimpleNamespace(focused=False)
    assert (s.state('Waiting for Tibia')['front'], s.state('Waiting for Tibia')['wait']) == (False, None)
    s.runner.get_context = lambda: SimpleNamespace(focused=True)
    assert (s.state('Close the dialog')['front'], s.state('Close the dialog')['wait']) == (True, 'Close the dialog')


def test_time_logged_out_is_its_own_part_of_the_session(playing):
    s = playing
    s.values['relog_enabled'] = True
    s.runner.relogger = Mock(in_game=False, status='Disconnected: logging back in shortly', out_since=None)
    s.runner.relogger.step.return_value = None
    s.play(1)
    assert s.state()['away']['text'] == 'Disconnected: logging back in shortly'
    s.runner.relogger.in_game = True
    s.play(1)
    state = s.state()
    assert [t['phase'] for t in state['track']] == ['runemaking', 'away', 'runemaking'] and state['away'] is None


@pytest.mark.parametrize('left, character', [(True, 'Logged out.'), (False, 'Tibia still shows the game')])
def test_the_end_says_why_and_whether_the_character_left(playing, left, character):
    s = playing
    s.features.timed_logout.return_value = left
    s.values.update(timer_enabled=True, logout_timer_minutes=1)
    s.play(61)
    state = s.state()
    assert state['mode'] == 'ended' and state['ended']['title'] == 'Session time reached'
    assert state['ended']['character'].startswith(character)
    assert state['track'][-1]['to'] is not None
    s.runner.record.end_by_user(s.runner)       # a late Stop does not change the reason
    assert s.state()['ended']['title'] == 'Session time reached'


def test_stop_is_told_and_everything_survives_json(playing):
    s = playing
    s.runner.record.end_by_user(s.runner)
    state = json.loads(json.dumps(s.state()))
    assert state['ended'] == {'title': 'You stopped it', 'character': 'Your character is still logged in.', 'bad': False}
    assert state['events'][0]['text'] == 'You stopped it in Making runes'


def test_the_list_of_events_stays_small(playing):
    for number in range(2000):
        playing.runner.record.told(str(number))
    assert len(playing.state()['events']) == 500 and playing.state()['events'][0]['text'] == '1999'

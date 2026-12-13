"""Somebody writes to you: what the rules get to know, and what is no message."""

from unittest.mock import patch

import pytest

from src.blocks.listening import LOOK_SECONDS, SHOW_SECONDS, Listening
from src.chat import Conversation, Look, Row
from src.flow import ANY, Condition, Flow, Phase, Spell, Transition
from tests.test_bot_runner import session  # noqa: F401  (fixture)

ME = 'Orla Venn'
CAST = 'adori gran mort'


@pytest.fixture
def ears(session):  # noqa: F811
    s = session
    s.values['listen_enabled'] = True
    s.lines, s.incidents = [f'18:00 {ME} [60]: {CAST}'], []
    s.runner.on_incident = lambda reason, kind, details: s.incidents.append(kind)

    class Reader:
        def read(self):
            return None if s.lines is None else Look(ME, tuple(Row(line, (0, n, 9, 9)) for n, line in enumerate(s.lines)))
    s.block = Listening(s.runner, Reader(), Conversation(colour=lambda row: 'near', wall=lambda: 0))
    s.runner.blocks = tuple(s.block if isinstance(block, Listening) else block for block in s.runner.blocks)
    s.runner.listening = s.block

    def says(name, text):
        s.lines = [*s.lines, f'18:00 {name} [60]: {text}']

    def look(after=LOOK_SECONDS):
        s.clock[0] += after
        s.runner.tick()
        return {name: value for name, value in s.runner.readings(s.clock[0]).items()
                if name in ('written_to', 'staff_wrote', 'quiet_minutes')}     # the two others have tests of their own
    s.says, s.look = says, look
    look()
    return s


def test_a_message_waits_until_you_answer(ears):
    s = ears
    assert s.look() == {'written_to': False, 'staff_wrote': False}
    s.says('Tarn Hollis', 'are you there?')
    assert s.look() == {'written_to': True, 'staff_wrote': False, 'quiet_minutes': 0}
    assert s.look(60) == {'written_to': True, 'staff_wrote': False, 'quiet_minutes': 1}
    s.says(ME, CAST)                            # the bot goes on casting: no answer
    assert s.look()['written_to']
    s.says(ME, 'yes, hi')
    assert s.look() == {'written_to': False, 'staff_wrote': False, 'quiet_minutes': 0}
    assert [(m['name'], m['mine']) for m in s.runner.record.chat] == [('Tarn Hollis', False), (ME, True)]
    assert s.incidents == ['written_to']


def test_a_gamemaster_is_remembered_after_your_answer(ears):
    s = ears
    s.says('GM Tibor', 'hello')
    s.look()
    s.says(ME, 'hi')
    assert s.look() == {'written_to': False, 'staff_wrote': True, 'quiet_minutes': 0}


def test_what_does_not_count(ears):
    s = ears
    s.values.update(listen_ignore='My Friend\nother one, Third', chat_messages=['brb'])
    s.says('Tarn Hollis', 'exura vita')
    s.says('my friend', 'hi')
    s.says('Third', 'hi')
    assert s.look()['written_to'] is False
    s.says('Tarn Hollis', 'hi')
    s.look()
    s.says(ME, 'brb')                           # the bot's own small talk answers nobody
    assert s.look()['written_to'] is True


def test_deaf_is_not_the_same_as_nobody_wrote(ears):
    s = ears
    s.runner.record.all_casts += 2              # two casts that did not show
    assert s.look()['written_to'] is False
    assert s.look(SHOW_SECONDS) == {}
    assert s.block.status(s.values, s.clock[0])['listen_paused']
    s.says(ME, CAST)
    assert s.look()['written_to'] is False
    s.lines = ['18:00 Wick Amber [284]: anyone?']     # the Help channel
    assert s.look() == {}
    s.lines = None
    assert s.look() == {}


def test_a_message_is_kept_while_it_cannot_hear(ears):
    s = ears
    s.says('Tarn Hollis', 'hi')
    s.look()
    s.lines = None
    assert s.look() == {'written_to': True}


def test_who_waits_and_since_when(ears):
    s = ears
    s.runner.record.wall = lambda: s.clock[0]
    s.says('Tarn Hollis', 'hi')
    s.look()
    since = round(s.clock[0] * 1000)
    s.says('GM Tibor', 'hello')
    s.says('Tarn Hollis', 'hello??')
    s.look()
    assert s.block.unanswered() == {'names': ['Tarn Hollis', 'GM Tibor'], 'since': since}
    s.values['listen_ignore'] = 'tarn hollis'       # "doesn't count", also for what they wrote before
    s.look()
    assert s.block.unanswered()['names'] == ['GM Tibor']
    s.block.no_answer_needed()
    assert s.block.unanswered() is None
    assert s.look() == {'written_to': False, 'staff_wrote': False, 'quiet_minutes': LOOK_SECONDS * 2 / 60}
    assert [m['staff'] for m in s.runner.record.chat] == [False, True, False]


def test_a_failing_look_does_not_stop_the_bot(ears):
    s = ears
    with patch.object(s.block.reader, 'read', side_effect=RuntimeError('no answer')):
        assert s.look() == {}
    assert 'listen' in s.runner.errors
    assert s.look()['written_to'] is False and 'listen' not in s.runner.errors


def test_switched_off_it_reads_nothing(ears):
    s = ears
    s.values['listen_enabled'] = False
    with patch.object(s.block.reader, 'read', side_effect=AssertionError):
        assert s.look() == {}


def test_rules_use_it_like_any_other_sensor(ears):
    """A phase to talk in, as anybody can put it together. Its own rules lead out, and nothing else does."""
    s = ears
    s.values['rune_enabled'] = True
    flow = Flow('work', (Phase('work', 'Work', Spell('f5', interval=1)), Phase('talk', 'Talk', own_rules=True),
                         Phase('end', 'End', ends_session=True)), (
        Transition(ANY, 'talk', (Condition('written_to', 'is', True),)),
        Transition('talk', 'end', (Condition('written_to', 'is', True, 120),)),
        Transition('talk', '<', (Condition('written_to', 'is', False), Condition('quiet_minutes', '>=', 5)))))
    s.runner.engine.replace(flow, s.clock[0])
    with patch.object(s.runner, '_sync_flow'):
        s.look()
        assert s.events.count('rune')
        s.says('Tarn Hollis', 'hi')
        s.look()
        cast = s.events.count('rune')
        s.look(60)
        s.says(ME, 'hello')
        s.look(50)
        s.look(240)
        assert (s.runner.phase.id, s.events.count('rune')) == ('talk', cast)
        s.look(61)
        assert s.runner.phase.id == 'work'
        s.says('Tarn Hollis', 'still there?')
        s.look()
        s.look(121)
        assert s.runner.phase.id == 'end' and s.stop.is_set()


def test_how_long_somebody_waits(ears):
    s = ears
    known = lambda: {name: value for name, value in s.block.readings(s.values, s.clock[0]).items() if name in ('unanswered_minutes', 'chat_unheard')}  # noqa: E731
    assert known() == {'unanswered_minutes': 0, 'chat_unheard': False}
    s.says('Tarn Hollis', 'hi')
    s.look()
    s.look(60)
    s.says('Wick Amber', 'hello')               # the first one counts
    s.look(60)
    assert known() == {'unanswered_minutes': 2, 'chat_unheard': False}
    s.lines = None
    s.look(60)
    assert known() == {'unanswered_minutes': 3, 'chat_unheard': True}
    s.block.back_in_game(s.clock[0])            # nobody can answer while logged out
    assert known()['unanswered_minutes'] == 0
    s.block.no_answer_needed()
    assert known() == {'chat_unheard': True}


# --- the phase that a quick choice adds (web/src/model/quick.ts; tests/shared/flows.json has the same one)

TALK = {'id': 'talking', 'label': 'Someone is talking', 'mark': 'talking', 'ownRules': True, 'blocks': []}
TALK_RULES = [
    {'id': 't1', 'mark': 'wrote', 'from': '*', 'to': 'talking', 'when': [{'sensor': 'written_to', 'op': 'is', 'value': True}]},
    {'id': 't2', 'mark': 'not_answered', 'from': 'talking', 'to': 'end', 'when': [{'sensor': 'unanswered_minutes', 'op': '>=', 'value': 2}]},
    {'id': 't3', 'mark': 'talk_over', 'from': 'talking', 'to': '<', 'when': [
        {'sensor': 'written_to', 'op': 'is', 'value': False}, {'sensor': 'quiet_minutes', 'op': '>=', 'value': 5}]},
    {'id': 't4', 'mark': 'not_heard', 'from': 'talking', 'to': '<', 'when': [
        {'sensor': 'chat_unheard', 'op': 'is', 'value': True, 'forSeconds': 600}]}]


@pytest.fixture
def talk(ears):
    s = ears
    s.values.update(rune_enabled=True, food_enabled=True)
    flow = {'initial': 'work', 'phases': [
        {'id': 'work', 'label': 'Work', 'blocks': [{'kind': 'cast', 'spell': 'x'}, {'kind': 'food'}]},
        {'id': 'rest', 'label': 'Rest', 'blocks': [{'kind': 'food'}]}, TALK,
        {'id': 'end', 'label': 'End', 'blocks': [{'kind': 'end'}]}],
        'rules': [{'id': 'r', 'from': 'work', 'to': 'rest', 'when': [{'sensor': 'phase_minutes', 'op': '>=', 'value': 60}]},
                  {'id': 'time', 'from': '*', 'to': 'end', 'when': [{'sensor': 'session_minutes', 'op': '>=', 'value': 240}]}, *TALK_RULES]}
    spell = {'id': 'x', 'name': 'X', 'hotkey': 'f5', 'mana': None, 'every': 1, 'soul': 0, 'makesRune': False}
    # A dict of its own: the settings of this fixture build the routine from cards.
    s.values = {**s.values, 'routine': {'spells': [spell], 'flow': flow, 'own': []}}
    s.runner.get_settings = lambda: s.values
    s.runner.get_ready = lambda: {'rune', 'food', 'listen'}
    s.at = lambda after=LOOK_SECONDS: s.look(after) and s.runner.phase.id or s.runner.phase.id
    assert s.at() == 'work'
    return s


def test_it_stands_still_until_the_talk_is_over_and_goes_back(talk):
    s = talk
    assert s.at(3600) == 'rest'
    s.says('Tarn Hollis', 'hi')
    assert s.at() == 'talking'
    before = list(s.events)
    assert s.at(100) == 'talking'
    s.says(ME, 'hello')
    assert s.at() == 'talking' and s.at(290) == 'talking' and s.events == before
    assert s.at(12) == 'rest' and not s.stop.is_set()


def test_nobody_answers_and_it_logs_out(talk):
    s = talk
    s.says('Tarn Hollis', 'hi')
    s.at()
    s.at(60)
    s.says('Tarn Hollis', 'hello?')             # asking again gives no more time
    assert s.at(58) == 'talking'
    assert s.at(3) == 'end'
    s.features.timed_logout.assert_called_once()
    assert s.runner.record.ended['title'] == 'Nobody answered'


def test_the_end_of_the_session_waits_for_the_talk(talk):
    s = talk
    s.says('Tarn Hollis', 'hi')
    s.at()
    s.says(ME, 'hello')
    s.at()
    s.runner.started_at -= 240 * 60
    assert s.at(200) == 'talking'
    assert s.at(110) == 'end'


def test_it_is_not_stuck_when_the_chat_cannot_be_read(talk):
    s = talk
    s.says('Tarn Hollis', 'hi')
    s.at()
    s.says(ME, 'hello')
    s.at()
    s.lines = None
    assert s.at() == 'talking' and s.at(590) == 'talking'
    assert s.at(12) == 'work'


def test_listening_switched_off_in_the_middle(talk):
    s = talk
    s.says('Tarn Hollis', 'hi')
    assert s.at() == 'talking'
    s.values['listen_enabled'] = False
    assert s.at() == 'work'

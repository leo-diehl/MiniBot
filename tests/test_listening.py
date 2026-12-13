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
                if name in ('written_to', 'staff_wrote', 'quiet_minutes')}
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

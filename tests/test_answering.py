"""Your answer from the page, written into the game's chat."""

from unittest.mock import Mock

import pytest

from src.blocks.answering import MOST, STUCK_SECONDS, WAIT_SECONDS, Unsendable, cleaned
from src.flow import ANY, BACK, Condition, Flow, Phase, Transition
from src.game_context import GameContext
from src.game_keyboard import GameKeyboard
from tests.test_bot_runner import session  # noqa: F401  (fixture)


class Box:
    """Tibia's chat box, and what went out of it."""

    def __init__(self, clock):
        self.clock, self.text, self.sent, self.pressed = clock, '', [], []
        self.focused = self.ready = self.sends = True
        self.late, self._before, self.swallows = False, '', ''

    def context(self):
        shown = self._before if self.late else self.text
        self._before = self.text
        return GameContext(observed_at=self.clock[0], focused=self.focused, input_monitoring=True, chat_ready=self.ready,
                           turn_ready=self.focused, chat_draft=shown, last_user_input=-1000)

    def type_text(self, text):
        self.text += ''.join(letter for letter in text if letter not in self.swallows)

    def press(self, key):
        self.pressed.append(key)
        if key == 'backspace':
            self.text = self.text[:-1]
        if key == 'enter' and self.sends:
            self.sent.append(self.text)
            self.text = self.text[:self.text.index('@', 1) + 1] + ' ' if self.text.startswith('@') else ''


@pytest.fixture
def phone(session):  # noqa: F811
    s = session
    s.box = Box(s.clock)
    s.features.controls = s.box
    s.features.to_front = Mock(side_effect=lambda: setattr(s.box, 'focused', True))
    s.log = []
    s.runner.get_context = s.box.context
    s.runner.guard_game_focus = True
    s.runner.write_log = s.log.append
    s.runner.record.chat.append({'at': 0, 'name': 'Tarn Hollis', 'text': 'hi', 'mine': False, 'private': True, 'staff': False})
    s.runner.listening.waiting, s.runner.listening.waiting_at = {'Tarn Hollis': 0}, s.clock[0]

    def run(seconds):
        for _ in range(round(seconds / 0.2)):
            s.clock[0] += 0.2
            s.runner.tick()
        return s.runner.answering.shown()
    s.run, s.begin = run, s.runner.answering.begin
    return s


def test_nearby(phone):
    s = phone
    s.begin('yes, I am here')
    assert s.run(0)['state'] == 'sending'
    assert s.run(6)['state'] == 'sent'
    assert s.box.sent == ['#s yes, I am here'] and s.box.text == ''
    assert s.runner.listening.unanswered() is None
    assert s.runner.record.chat[-1] == {**s.runner.record.chat[-1], 'text': 'yes, I am here', 'mine': True, 'private': False}


def test_to_one_person_and_the_name_does_not_stay_in_the_box(phone):
    s = phone
    s.begin('hello', 'Tarn Hollis')
    assert s.run(8)['state'] == 'sent'
    assert s.box.sent == ['@Tarn Hollis@ hello'] and s.box.text == ''
    assert 'You answered Tarn Hollis privately from the page: hello' in s.log


def test_the_box_shows_everything_a_moment_later(phone):
    s = phone
    s.box.late = True
    s.begin('hello there', 'Tarn Hollis')
    assert s.run(15)['state'] == 'sent' and s.box.sent == ['@Tarn Hollis@ hello there'] and s.box.text == ''


def test_tibia_is_brought_to_the_front(phone):
    s = phone
    s.box.focused = False
    s.begin('hi')
    assert s.run(5)['state'] == 'sent'
    s.features.to_front.assert_called_once()


def test_it_does_not_come_too_late(phone):
    s = phone
    s.box.ready = False
    s.begin('hi')
    assert s.run(WAIT_SECONDS - 1)['state'] == 'sending'
    assert 'takes no text' in s.run(2)['why']
    s.box.ready = True
    s.run(5)
    assert s.box.sent == [] and s.box.text == ''


def test_text_that_is_yours_stays_until_you_say_so(phone):
    s = phone
    s.box.text = 'selling bl'
    s.begin('hi')
    assert s.run(1) == {'id': s.runner.answering.job['id'], 'state': 'failed', 'draft': 'selling bl',
                        'why': "There is text in Tibia's chat that was not sent"}
    assert s.box.text == 'selling bl'
    s.begin('hi', erase=True)
    assert s.run(6)['state'] == 'sent' and s.box.sent == ['#s hi']


@pytest.mark.parametrize('left', ['#s exr', '@Tarn Hollis@ '])
def test_what_the_bot_left_there_is_erased(phone, left):
    s = phone
    s.values['chat_messages'] = ['exrua']
    s.box.text = left
    s.begin('hi')
    assert s.run(6)['state'] == 'sent' and s.box.sent == ['#s hi']


def test_nothing_is_sent_when_the_box_holds_something_else(phone):
    s = phone
    s.box.swallows = 'e'
    s.begin('hello')
    shown = s.run(STUCK_SECONDS + 4)
    assert shown['state'] == 'failed' and 'other letters' in shown['why']
    assert s.box.sent == [] and 'enter' not in s.box.pressed and s.box.text == ''
    assert s.runner.listening.unanswered()


def test_an_enter_that_does_nothing(phone):
    s = phone
    s.box.sends = False
    s.begin('hello')
    assert s.run(STUCK_SECONDS + 6)['why'] == 'Tibia did not send it'
    assert s.box.text == ''


def test_another_app_comes_to_the_front_in_the_middle(phone):
    s = phone
    s.begin('a longer text than one tick takes')
    s.run(1)
    s.box.focused = False
    typed = s.box.text
    assert 0 < len(typed) < 20
    assert s.run(STUCK_SECONDS + 1)['why'] == 'Tibia is not in front'
    assert s.box.text == typed and s.box.sent == []


def test_one_at_a_time_and_only_to_who_wrote(phone):
    s = phone
    with pytest.raises(Unsendable, match='did not write'):
        s.begin('hi', 'Wick Amber')
    s.begin('hi')
    with pytest.raises(Unsendable, match='still being written'):
        s.begin('again')


def test_what_a_phone_types():
    assert cleaned(' it’s  “me” …\n ok — é ') == 'it\'s "me" ... ok - é'
    for text, why in (('  ', 'first'), ('x' * (MOST + 1), 'Too long'), ('hi 😀', '😀')):
        with pytest.raises(Unsendable, match=why):
            cleaned(text)


def test_letters_of_any_keyboard(monkeypatch):
    monkeypatch.setattr('src.game_keyboard.pyautogui.failSafeCheck', lambda: None)
    native = Mock(CGEventCreateKeyboardEvent=lambda source, code, down: {'down': down})
    native.CGEventKeyboardSetUnicodeString = lambda event, length, text: event.update(text=text, length=length)
    GameKeyboard(native=native, mapping={}, sleep=Mock(), trace=Mock()).type_text('é"')
    assert [(call.args[1]['text'], call.args[1]['down']) for call in native.CGEventPost.call_args_list] == [
        ('é', True), ('é', False), ('"', True), ('"', False)]


# --- Go on, and Log out

WROTE = Condition('written_to', 'is', True)


@pytest.fixture
def talking(phone):
    s = phone
    s.runner._sync_flow = lambda values, now: None
    s.runner.engine.replace(Flow('a', (Phase('a', 'A'), Phase('b', 'B'), Phase('talk', 'Talk', own_rules=True),
                                       Phase('other', 'Other end', ends_session=True), Phase('end', 'End', ends_session=True)), (
        Transition('a', 'b', (Condition('phase_minutes', '>=', 0),)), Transition(ANY, 'talk', (WROTE,)),
        Transition('b', 'other', (Condition('phase_minutes', '>=', 600),)),
        Transition('talk', 'end', (Condition('unanswered_minutes', '>=', 2),)),
        Transition('talk', BACK, (Condition('quiet_minutes', '>=', 5),)))), s.clock[0])
    s.values['listen_enabled'] = True
    s.runner.get_ready = lambda: {'listen'}
    s.runner.listening.look = lambda values, now: None
    s.runner.listening.hears = True
    s.run(0.4)
    assert s.runner.phase.id == 'talk'
    return s


def test_go_on_goes_back_at_once(talking):
    s = talking
    s.runner.ask(s.runner.go_on)
    s.run(1)
    assert s.runner.phase.id == 'b' and s.runner.listening.unanswered() is None
    assert 'Talk → A: you said so' in [event['text'] for event in s.runner.record.events]
    s.runner.ask(s.runner.go_on)            # nothing to go back from
    s.run(1)
    assert s.runner.phase.id == 'b'


def test_log_out_takes_the_ending_of_this_phase(talking):
    s = talking
    s.runner.ask(s.runner.log_out)
    s.run(1)
    assert s.runner.phase.id == 'end' and s.stop.is_set()
    s.features.timed_logout.assert_called_once()
    assert s.runner.record.ended['title'] == 'You ended it'


def test_log_out_works_without_an_ending(phone):
    s = phone
    s.runner._sync_flow = lambda values, now: None
    s.runner.engine.replace(Flow('a', (Phase('a', 'A'),)), s.clock[0])
    s.runner.ask(s.runner.log_out)
    s.run(1)
    s.features.timed_logout.assert_called_once()


def test_your_own_typing_is_never_erased(phone):
    """You begin to type on the Mac while the answer is on its way."""
    s = phone
    s.begin('a longer text than one tick takes')
    s.run(1)
    s.box.text = 'wait ' + s.box.text
    assert s.run(3)['state'] == 'failed'
    assert s.box.text.startswith('wait ') and s.box.sent == []
    s.box.text = ''
    old = s.runner.get_context
    s.runner.get_context = lambda: GameContext(observed_at=s.clock[0] - 0.4, focused=True, input_monitoring=True,
                                               chat_ready=True, turn_ready=True)
    s.begin('hi')
    s.run(0.2)                                  # what is known is from before you pressed Send
    assert s.box.text == ''
    s.runner.get_context = old
    assert s.run(6)['state'] == 'sent'


def test_keys_that_fail_do_not_stop_the_bot(phone):
    s = phone
    s.box.type_text = Mock(side_effect=RuntimeError('no keys'))
    s.begin('hi')
    assert s.run(2)['why'] == 'The Mac did not take the keys: no keys'
    s.box.focused = False
    s.features.to_front = Mock(side_effect=RuntimeError('no'))
    s.begin('hi')
    assert s.run(WAIT_SECONDS + 1)['why'] == 'Tibia is not in front'
    assert not s.stop.is_set()


def test_an_answer_before_anybody_wrote_in_this_session(phone):
    """2026-12-15 22:17: the bot stopped, because its status looked for a last message that was not there yet."""
    s = phone
    s.runner.record.chat.clear()
    s.runner.listening.waiting = {}
    s.values['listen_enabled'] = True
    s.runner.get_ready = lambda: {'listen'}
    s.runner.listening.hears = True
    s.runner.listening.look = lambda values, now: None      # what the chat shows comes later
    s.begin('hello')
    s.run(6)
    assert s.runner.status_snapshot()['listen'] == 'You answered just now'


def test_a_status_that_fails_does_not_stop_the_bot(phone):
    s = phone
    s.runner.answering.status = Mock(side_effect=IndexError('no'))
    assert s.runner.status_snapshot()['answer'] == 'Could not run: no'
    assert not s.stop.is_set()

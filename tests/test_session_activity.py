"""Random activity scheduling, focus/draft guards, and exclusive input sequences."""

from copy import deepcopy
from dataclasses import replace
from unittest.mock import Mock, call

import pytest

from src.activity_messages import DEFAULT_MESSAGES, is_spell, validate_messages
from src.game_context import GameContext, MacInputMonitor
from src.managers.settings_manager import DEFAULTS, validate_settings
from src.session_activity import SessionActivity


class RandomChoices:
    def uniform(self, low, high):
        return low

    def randint(self, low, high):
        return 2

    def choice(self, options):
        return options[0]


@pytest.fixture
def activity():
    clock = [100.0]
    controls = Mock()
    engine = SessionActivity(Mock(), clock=lambda: clock[0], rng=RandomChoices(), controls=controls)
    values = deepcopy(DEFAULTS)
    values.update(dance_enabled=True, chat_enabled=True)
    engine.sync(values, {'dance', 'chat'}, clock[0])
    return engine, values, clock, controls


def context(now, **changes):
    return replace(GameContext(observed_at=now, focused=True, input_monitoring=True,
                               last_user_input=0, chat_ready=True, turn_ready=True), **changes)


def test_default_messages_are_distinct_and_all_invalid_spells():
    assert len(DEFAULT_MESSAGES) == 20
    assert len(set(DEFAULT_MESSAGES)) == 20
    assert validate_messages(DEFAULT_MESSAGES) == list(DEFAULT_MESSAGES)
    assert not any(is_spell(message) for message in DEFAULT_MESSAGES)


@pytest.mark.parametrize('message', ['exura', ' EXURA VITA ', 'exura!', 'exura.vita', 'adori gran mort', 'exura sio Alice', 'exani hur up'])
def test_valid_spell_variants_are_rejected(message):
    with pytest.raises(ValueError, match='real spell'):
        validate_messages([message])


@pytest.mark.parametrize('message', ['#y hello', '/logout', 'hello\x1b', 'äöå', 'x'*81])
def test_control_sequences_commands_and_oversize_text_are_rejected(message):
    with pytest.raises(ValueError):
        validate_messages([message])


def test_message_edits_and_bad_intervals_keep_last_valid_values():
    valid, errors = validate_settings({
        'chat_messages': 'exura', 'dance_interval': '7', 'dance_interval_max': '4',
        'rune_key': 'f5',
    }, DEFAULTS)
    assert 'chat_messages' in errors
    assert 'dance_interval_max' in errors
    assert 'chat_messages' not in valid and 'dance_interval' not in valid
    assert valid['rune_key'] == 'f5'


def test_intervals_are_minutes_sampled_once_and_never_fire_on_enable(activity):
    engine, values, clock, controls = activity
    assert engine.due == {'dance': 340, 'chat': 1000}
    for now in (101, 120, 200):
        clock[0] = now
        engine.sync(values, {'dance', 'chat'}, now)
        engine.step(context(now), now)
    assert engine.due == {'dance': 340, 'chat': 1000}
    assert not controls.mock_calls


@pytest.mark.parametrize('change', [
    {'focused':False}, {'input_monitoring':False}, {'last_user_input':338},
    {'chat_draft':'my draft'}, {'turn_ready':False}, {'observed_at':330},
])
def test_turns_wait_for_focus_idle_and_an_empty_input(activity, change):
    engine, _, clock, controls = activity
    clock[0] = 340
    engine.step(context(340, **change), 340)
    assert not controls.mock_calls
    assert not engine.input_pending


def test_command_is_released_after_each_turn_and_on_input_failure(activity):
    engine, _, clock, controls = activity
    clock[0] = 340
    engine.step(context(340), 340)
    assert controls.mock_calls == [call.keyDown('command'), call.press('left'), call.keyUp('command')]
    assert engine.input_pending
    clock[0] = 341
    controls.press.side_effect = OSError('input unavailable')
    with pytest.raises(OSError):
        engine.step(context(341), 341)
    assert controls.mock_calls[-1] == call.keyUp('command')
    assert not engine.input_pending


def test_turn_sequence_is_cancelled_by_real_user_input(activity):
    engine, _, clock, controls = activity
    clock[0] = 340
    engine.step(context(340), 340)
    controls.reset_mock()
    clock[0] = 341
    engine.step(context(341, last_user_input=341), 341)
    assert not controls.mock_calls
    assert not engine.input_pending


def test_text_is_sent_only_after_exact_local_payload_is_observed(activity):
    engine, _, clock, controls = activity
    engine.due['dance'] = 2000
    clock[0] = 1000
    draft = ''
    for _ in range(100):
        engine.step(context(clock[0], chat_draft=draft), clock[0])
        draft = ''.join(c.args[0] for c in controls.write.call_args_list)
        clock[0] += 0.2
        if controls.press.called:
            break
    assert draft == '#s exrua'
    controls.press.assert_called_once_with('enter')
    assert not engine.input_pending
    assert engine.due['chat'] > clock[0]
    assert engine.last_message == 'exrua'


def test_user_draft_is_never_cleared_or_sent(activity):
    engine, _, clock, controls = activity
    engine.due['dance'] = 2000
    clock[0] = 1000
    engine.step(context(1000, chat_draft='hello friend'), 1000)
    assert not controls.mock_calls
    assert not engine.input_pending


def test_interruption_leaves_partial_text_unsent(activity):
    engine, _, clock, controls = activity
    engine.due['dance'] = 2000
    clock[0] = 1000
    engine.step(context(1000), 1000)
    assert engine.active['typed'] == '#'
    clock[0] = 1001
    engine.step(context(1001, chat_draft='#', last_user_input=1001), 1001)
    controls.press.assert_not_called()
    assert engine.active is None
    assert engine.waiting_for_draft
    assert not engine.input_pending
    assert 'partial message left unsent' in engine.detail['chat']


def test_changed_chat_text_never_gets_enter(activity):
    engine, _, clock, controls = activity
    engine.due['dance'] = 2000
    clock[0] = 1000
    engine.step(context(1000), 1000)
    clock[0] = 1001
    engine.step(context(1001, chat_draft='#something else'), 1001)
    controls.press.assert_not_called()
    assert engine.active is None
    assert engine.waiting_for_draft
    assert not engine.input_pending


def test_chat_off_never_types_or_opens_chat(activity):
    engine, _, clock, controls = activity
    engine.due['dance'] = 2000
    clock[0] = 1000
    engine.step(context(1000, chat_ready=False), 1000)
    assert not controls.mock_calls


def test_own_injected_input_is_not_treated_as_user_typing():
    clock = [100]
    monitor = MacInputMonitor(clock=lambda: clock[0])
    clock[0] = 200
    monitor.record_source(monitor._pid)
    assert monitor.last_user_input == 100
    monitor.record_source(0)
    assert monitor.last_user_input == 200


def test_interrupted_text_holds_activity_until_draft_is_cleared(activity):
    engine, values, clock, controls = activity
    engine.due['dance'] = 2000
    clock[0] = 1000
    engine.step(context(1000), 1000)
    clock[0] = 1001
    engine.step(context(1001, chat_draft='#mine', last_user_input=1001), 1001)
    assert engine.waiting_for_draft and not engine.input_pending
    engine.sync(values, {'dance'}, 1002)  # Turning text off does not discard a user's draft.
    clock[0] = 1010
    engine.step(context(1010, chat_draft='#mine'), 1010)
    assert engine.waiting_for_draft and not engine.input_pending
    assert 'function hotkeys continue' in engine.status(1010)['chat']
    engine.step(context(1010), 1010)
    assert not engine.input_pending
    assert not engine.waiting_for_draft
    controls.press.assert_not_called()


def test_message_selection_avoids_immediate_repeats(activity):
    engine, _, clock, controls = activity
    engine.last_message = 'exrua'
    engine.due['dance'] = 2000
    clock[0] = 1000
    engine.step(context(1000), 1000)
    assert engine.active['message'] != 'exrua'


def test_transient_ax_window_loss_during_typing_waits_and_resumes(activity):
    engine, _, clock, controls = activity
    engine.due['dance'] = 2000
    clock[0] = 1000
    engine.step(context(1000), 1000)
    assert engine.active['typed'] == '#'
    clock[0] = 1000.2
    engine.step(context(1000.2, turn_ready=False, chat_ready=False, activity_ready=False), 1000.2)
    assert engine.active is not None
    assert not engine.waiting_for_draft
    controls.write.assert_called_once_with('#')
    clock[0] = 1000.4
    engine.step(context(1000.4, chat_draft='#'), 1000.4)
    assert engine.active['typed'] == '#s'
    controls.press.assert_not_called()


def test_persistent_unreadable_chat_aborts_without_owning_routine_input(activity):
    engine, _, clock, controls = activity
    engine.due['dance'] = 2000
    clock[0] = 1000
    engine.step(context(1000), 1000)
    clock[0] = 1003
    engine.step(context(1003, turn_ready=False, chat_ready=False, activity_ready=False), 1003)
    assert engine.active is None
    assert engine.waiting_for_draft
    assert not engine.input_pending
    controls.press.assert_not_called()

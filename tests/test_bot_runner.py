"""Routine actions stay responsive and never interrupt a selected fishing rod."""

from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock, patch
import threading

import pytest

from src.auto_fishing import FishingBot
from src.managers.bot_runner import BotRunner, ConfirmedReading, FEATURES
from src.managers.settings_manager import DEFAULTS


@pytest.fixture
def session():
    values = deepcopy(DEFAULTS)
    values.update(foods=[{'key': 'f9', 'region': None}], fish_key='f4', rune_key='f5', ring_key='f8',
                  rune_soul_resume=1, rune_soul_rest_enabled=False)    # resting has its own tests
    events = []
    fishing = FishingBot(region=(0, 0, 256, 256))
    fishing._get_unique_water_tiles = Mock(return_value=[(20, 30), (40, 50)])
    features = SimpleNamespace(
        fishing_bot=fishing, eat_food=Mock(side_effect=lambda key: events.append('food')),
        make_rune=Mock(side_effect=lambda key: events.append('rune')),
        auto_tab=Mock(side_effect=lambda: events.append('tab')),
        check_safety=Mock(return_value=False), timed_logout=Mock(),
        random_interval=lambda low, high: low,
    )
    rings = Mock(status='Waiting', paused=False, attempts=0, last_match=None, last_capture_at=None,
                 empty_frames=0, next_equip=0)
    rings.run_cycle.return_value = False
    clock = [100.0]
    stop = threading.Event()
    # One capture counts: these tests cover scheduling rules, not reading confirmation.
    runner = BotRunner(features, rings, lambda: values, lambda: set(FEATURES), stop, Mock(), clock=lambda: clock[0],
                       confirmations=1)
    with patch('src.auto_fishing.pyautogui.press', side_effect=lambda key: events.append('rod' if key == 'f4' else key)), \
         patch('src.auto_fishing.pyautogui.click', side_effect=lambda point: events.append('water')), \
         patch('src.auto_fishing.random.uniform', return_value=0.2):
        yield SimpleNamespace(values=values, events=events, runner=runner, features=features,
                              rings=rings, clock=clock, stop=stop)


def test_food_runes_and_rings_yield_to_rod_then_run_between_casts(session):
    s = session
    s.values.update(food_enabled=True, rune_enabled=True, fish_enabled=True, ring_enabled=True)
    for now in (100, 100.05, 100.1):
        s.clock[0] = now
        s.runner.tick()
    assert s.events == ['food', 'rune', 'rod']
    s.runner.next_actions['food'] = 0
    s.runner.next_actions['rune'] = 0
    s.rings.run_cycle.reset_mock()
    s.clock[0] = 100.15
    s.runner.tick()
    assert s.events == ['food', 'rune', 'rod']
    s.rings.run_cycle.assert_not_called()
    s.clock[0] = 100.35
    s.runner.tick()
    assert s.events[-1] == 'water'
    s.rings.run_cycle.assert_not_called()
    s.clock[0] = 100.4
    s.runner.tick()
    assert s.events[-1] == 'food'
    s.clock[0] = 100.45
    s.runner.tick()
    assert s.events[-1] == 'rune'
    assert s.events.count('rod') == 1


def test_tab_switch_waits_for_water_click_and_rescans_next_tab(session):
    s = session
    s.values['fish_enabled'] = True
    s.runner.tick()
    assert s.events == ['rod']
    s.values['tab_enabled'] = True
    s.clock[0] = 100.3
    s.runner.tick()
    assert s.events == ['rod', 'water']
    s.clock[0] = 100.4
    s.runner.tick()
    assert s.events[-1] == 'tab'
    assert not s.features.fishing_bot.cached_tiles
    s.clock[0] = 100.6
    s.runner.tick()
    assert s.events[-1] == 'tab'
    s.clock[0] = 101
    s.runner.tick()
    assert s.events[-1] == 'rod'
    assert s.features.fishing_bot._get_unique_water_tiles.call_count == 2


def test_live_interval_edits_reschedule_and_update_countdown(session):
    s = session
    s.values['food_enabled'] = True
    s.runner.tick()
    s.clock[0] = 110
    s.values['food_interval'] = 12
    s.runner.tick()
    assert s.runner.next_actions['food'] == 122
    assert s.runner.status_snapshot()['food'] == 'Next action in 12s'
    assert s.events == ['food']


def test_timer_shortening_uses_elapsed_session_time(session):
    s = session
    s.values.update(timer_enabled=True, logout_timer_minutes=60)
    s.runner.tick()
    s.clock[0] = 280
    s.values['logout_timer_minutes'] = 2
    s.runner.tick()
    assert s.stop.is_set()
    s.features.timed_logout.assert_called_once()
    assert not s.events


def test_danger_cancels_pending_cast(session):
    s = session
    s.values['fish_enabled'] = True
    s.runner.tick()
    s.values['logout_enabled'] = True
    s.features.check_safety.return_value = True
    s.clock[0] = 101
    s.runner.tick()
    assert s.stop.is_set()
    assert s.events == ['rod']


def test_turning_off_fishing_cancels_target_before_other_actions(session):
    s = session
    s.values['fish_enabled'] = True
    s.runner.tick()
    s.values.update(fish_enabled=False, food_enabled=True)
    s.clock[0] = 100.1
    s.runner.tick()
    assert s.events == ['rod', 'esc', 'food']
    assert not s.features.fishing_bot.input_pending


def test_stop_prevents_any_further_input(session):
    s = session
    s.values.update(food_enabled=True, fish_enabled=True)
    s.stop.set()
    s.runner.tick()
    assert not s.events


def test_retry_request_resets_only_ring_state(session):
    s = session
    s.values.update(ring_enabled=True, fish_enabled=True)
    s.runner.tick()
    s.rings.reset.reset_mock()
    s.runner.retry_rings.set()
    s.clock[0] = 100.1
    s.runner.tick()
    s.rings.reset.assert_called_once()
    assert s.features.fishing_bot.input_pending


def enable_soul_guard(s, mode='wait'):
    s.values.update(rune_enabled=True, ring_enabled=True, rune_soul_enabled=True,
                    rune_soul_mode=mode, rune_soul_minimum=2,
                    rune_fallback_key='f6', rune_fallback_interval=7,
                    soul_region={'left': 1, 'top': 2, 'width': 20, 'height': 12})


def test_low_soul_waits_then_resumes_runes(session):
    s = session
    enable_soul_guard(s)
    with patch('src.managers.bot_runner.screen_reader.read_region', side_effect=[(0, 'match', 1), (3, 'match', 1)]):
        s.runner.tick()
        s.features.make_rune.assert_not_called()
        assert 'waiting for soul' in s.runner.status_snapshot()['rune']
        s.clock[0] = 101
        s.runner.tick()
    s.features.make_rune.assert_called_once_with('f5')
    assert 'Soul 3' in s.runner.status_snapshot()['rune']


def test_alternate_spell_uses_own_interval_and_switches_back_on_recovery(session):
    s = session
    enable_soul_guard(s, 'alternate')
    with patch('src.managers.bot_runner.screen_reader.read_region', side_effect=[(0, 'match', 1), (3, 'match', 1)]):
        s.runner.tick()
        s.features.make_rune.assert_called_once_with('f6')
        assert s.runner.next_actions['rune'] == 107
        assert 'alternate spell in 7s' in s.runner.status_snapshot()['rune']
        s.clock[0] = 100.5
        s.runner.tick()
        assert s.features.make_rune.call_count == 1
        s.clock[0] = 101
        s.runner.tick()
    assert [call.args[0] for call in s.features.make_rune.call_args_list] == ['f6', 'f5']


def test_stop_mode_prevents_both_runes_and_rings_before_any_input(session):
    s = session
    enable_soul_guard(s, 'stop')
    callback = Mock()
    s.runner.on_untick = callback
    with patch('src.managers.bot_runner.screen_reader.read_region', return_value=(0, 'match', 1)):
        s.runner.tick()
        s.clock[0] = 102
        s.runner.tick()
    assert s.runner.phase.id == 'soul_stop'
    callback.assert_called_once()
    s.features.make_rune.assert_not_called()
    s.rings.run_cycle.assert_not_called()
    assert not s.events
    assert 'Stopped because soul' in s.runner.status_snapshot()['ring']


@pytest.mark.parametrize('mode', ['wait', 'alternate', 'stop'])
def test_unreadable_soul_never_means_depleted_or_triggers_alternate_spell(session, mode):
    s = session
    enable_soul_guard(s, mode)
    s.runner.on_untick = Mock()
    with patch('src.managers.bot_runner.screen_reader.read_region', return_value=(None, 'unreadable', 0)):
        s.runner.tick()
    s.features.make_rune.assert_not_called()
    s.runner.on_untick.assert_not_called()
    assert s.runner.phase.id == 'runemaking'
    assert 'unreadable' in s.runner.status_snapshot()['rune']


def test_soul_capture_error_pauses_runes_without_stopping_food(session):
    s = session
    enable_soul_guard(s)
    s.values['food_enabled'] = True
    with patch('src.managers.bot_runner.screen_reader.read_region', side_effect=OSError('capture failed')):
        s.runner.tick()
    assert s.events == ['food']
    assert s.runner.soul_state == 'unknown'
    assert not s.stop.is_set()


def test_required_soul_blocks_rune_before_count_reaches_zero(session):
    s = session
    enable_soul_guard(s)
    s.values['rune_soul_minimum'] = 3
    with patch('src.managers.bot_runner.screen_reader.read_region', return_value=(2, 'match', 1)):
        s.runner.tick()
    assert s.runner.phase.id == 'low_soul'
    s.features.make_rune.assert_not_called()


def test_disabled_soul_guard_keeps_interval_rune_making(session):
    s = session
    s.values['rune_enabled'] = True
    with patch('src.managers.bot_runner.screen_reader.read_region') as read:
        s.runner.tick()
    read.assert_not_called()
    s.features.make_rune.assert_called_once_with('f5')


def enable_mana(s, cost=100):
    s.values.update(rune_enabled=True, rune_mana_enabled=True, rune_mana_cost=cost,
                    mana_region={'left': 50, 'top': 60, 'width': 36, 'height': 11})


def test_mana_threshold_casts_without_waiting_for_rune_interval(session):
    s = session
    enable_mana(s)
    mana = [99]
    with patch('src.managers.bot_runner.screen_reader.read_region', side_effect=lambda *args: (mana[0], 'match', 2)):
        s.runner.tick()
        s.features.make_rune.assert_not_called()
        mana[0] = 100
        s.clock[0] = 100.5
        s.runner.tick()
    s.features.make_rune.assert_called_once_with('f5')
    assert s.runner.awaiting_mana is not None


def test_same_mana_after_cast_does_not_repeat_and_requires_retry(session):
    s = session
    enable_mana(s)
    with patch('src.managers.bot_runner.screen_reader.read_region', return_value=(500, 'match', 3)):
        for step in range(13):          # the bot checks mana every 0.5 s
            s.clock[0] = 100 + step * 0.5
            s.runner.tick()
        assert s.features.make_rune.call_count == 1
        assert s.runner.mana_fault
        assert 'did not cast' in s.runner.status_snapshot()['rune']
        s.runner.retry_spells.set()
        s.clock[0] = 107
        s.runner.tick()
        assert s.features.make_rune.call_count == 2
        assert not s.runner.mana_fault


def test_mana_spend_confirmation_and_short_input_guard(session):
    s = session
    enable_mana(s)
    mana = [500]
    with patch('src.managers.bot_runner.screen_reader.read_region', side_effect=lambda *args: (mana[0], 'match', 3)):
        s.runner.tick()
        mana[0] = 400
        s.clock[0] = 100.5
        s.runner.tick()
        assert s.runner.awaiting_mana is None
        assert s.features.make_rune.call_count == 1
        s.clock[0] = 102
        s.runner.tick()
        assert s.features.make_rune.call_count == 2


def test_unreadable_mana_pauses_spells_and_keeps_food_running(session):
    s = session
    enable_mana(s)
    s.values['food_enabled'] = True
    with patch('src.managers.bot_runner.screen_reader.read_region', return_value=(None, 'unreadable', 0)):
        s.runner.tick()
    s.features.make_rune.assert_not_called()
    assert s.events == ['food']
    assert 'Mana unreadable' in s.runner.status_snapshot()['rune']
    assert s.runner.status_snapshot()['rune_paused']


def test_soul_alternate_and_rune_have_separate_mana_requirements(session):
    s = session
    enable_soul_guard(s, 'alternate')
    enable_mana(s)
    s.values['rune_fallback_mana_cost'] = 20
    soul, mana = [0], [19]
    def read(region, font):
        return ((soul[0] if font == 'soul' else mana[0]), 'match', 2)
    with patch('src.managers.bot_runner.screen_reader.read_region', side_effect=read):
        s.runner.tick()
        s.features.make_rune.assert_not_called()
        mana[0] = 20
        s.clock[0] = 100.5
        s.runner.tick()
        s.features.make_rune.assert_called_once_with('f6')
        soul[0], mana[0] = 3, 0
        s.clock[0] = 101
        s.runner.tick()
        assert s.features.make_rune.call_count == 1
        mana[0] = 100
        s.clock[0] = 103
        s.runner.tick()
    assert [c.args[0] for c in s.features.make_rune.call_args_list] == ['f6', 'f5']


def test_tab_switch_waits_for_mana_confirmation_then_reads_new_tab(session):
    s = session
    enable_mana(s)
    s.values['tab_enabled'] = True
    mana = [500]
    with patch('src.managers.bot_runner.screen_reader.read_region', side_effect=lambda *args: (mana[0], 'match', 3)):
        s.runner.tick()
        s.clock[0] = 100.2
        s.runner.tick()
        s.features.auto_tab.assert_not_called()
        mana[0] = 400
        s.clock[0] = 100.5
        s.runner.tick()
        s.features.auto_tab.assert_called_once()
        mana[0] = 0
        s.clock[0] = 101.1
        s.runner.tick()
    assert s.features.make_rune.call_count == 1
    assert s.runner.mana_value == 0


def test_mana_driven_input_errors_back_off_instead_of_retrying_each_tick(session):
    s = session
    enable_mana(s)
    s.features.make_rune.side_effect = OSError('input unavailable')
    with patch('src.managers.bot_runner.screen_reader.read_region', return_value=(500, 'match', 3)):
        for now in (100, 100.1, 100.5, 101, 104):
            s.clock[0] = now
            s.runner.tick()
        assert s.features.make_rune.call_count == 1
        s.clock[0] = 106
        s.runner.tick()
        assert s.features.make_rune.call_count == 2


def test_activity_waits_for_rod_targeting_then_owns_input_until_complete(session):
    from src.game_context import GameContext
    s = session
    activity = Mock(input_pending=False, waiting_for_draft=False)
    activity.step.return_value = False
    s.runner.activity = activity
    s.values['fish_enabled'] = True
    s.runner.tick()
    assert s.events == ['rod']
    activity.step.reset_mock()
    s.clock[0] = 100.3
    s.runner.tick()
    assert s.events[-1] == 'water'
    activity.step.assert_not_called()
    activity.input_pending = True
    s.values.update(rune_enabled=True, food_enabled=True, ring_enabled=True, tab_enabled=True)
    s.rings.run_cycle.reset_mock()
    s.clock[0] = 100.4
    s.runner.tick()
    activity.step.assert_called_once()
    assert s.events == ['rod', 'water']
    s.rings.run_cycle.assert_not_called()


def test_activity_cannot_interrupt_mana_confirmation(session):
    s = session
    enable_mana(s)
    activity = Mock(input_pending=False, waiting_for_draft=False)
    activity.step.return_value = False
    s.runner.activity = activity
    with patch('src.managers.bot_runner.screen_reader.read_region', return_value=(500, 'match', 3)):
        s.runner.tick()
        assert s.runner.awaiting_mana is not None
        s.clock[0] = 100.5
        s.runner.tick()
    activity.step.assert_not_called()


def test_logout_timer_keeps_priority_while_activity_holds_input(session):
    s = session
    activity = Mock(input_pending=True, waiting_for_draft=False)
    s.runner.activity = activity
    s.values.update(timer_enabled=True, logout_timer_minutes=1)
    s.clock[0] = 160
    s.runner.tick()
    s.features.timed_logout.assert_called_once()
    assert s.stop.is_set()
    activity.step.assert_not_called()


@pytest.mark.parametrize('context_changes', [
    {'focused': False}, {'observed_at': 98}, {'turn_ready': False},
])
def test_game_actions_and_ring_retries_wait_for_fresh_game_focus(session, context_changes):
    from dataclasses import replace
    from src.game_context import GameContext
    s = session
    context = replace(GameContext(observed_at=100, focused=True, turn_ready=True), **context_changes)
    s.runner.guard_game_focus = True
    s.runner.get_context = lambda: context
    s.values.update(food_enabled=True, rune_enabled=True, ring_enabled=True, fish_enabled=True)
    for _ in range(20):
        s.runner.tick()
    assert s.events == []
    s.rings.run_cycle.assert_not_called()
    snapshot = s.runner.status_snapshot()
    assert snapshot['game_waiting'].startswith('Waiting')
    assert snapshot['ring'] == snapshot['rune'] == snapshot['game_waiting']
    context = GameContext(observed_at=100, focused=True, turn_ready=True)
    s.runner.tick()
    s.rings.run_cycle.assert_called_once()
    assert s.events == ['food']
    assert s.runner.status_snapshot()['game_waiting'] is None


def test_focus_is_rechecked_before_ring_hotkey_after_screen_capture(session):
    from src.game_context import GameContext
    s = session
    s.runner.guard_game_focus = True
    context = GameContext(observed_at=100, focused=True, turn_ready=True)
    s.runner.get_context = lambda: context
    s.values['ring_enabled'] = True

    def capture_then_equip(key, region, should_continue, now):
        nonlocal context
        context = GameContext(observed_at=100, focused=False)
        assert not should_continue()
        return False

    s.rings.run_cycle.side_effect = capture_then_equip
    s.runner.tick()
    s.rings.run_cycle.assert_called_once()
    assert not s.events


def test_unfocused_game_does_not_read_soul_or_mana_but_tabs_can_still_switch(session):
    from src.game_context import GameContext
    s = session
    s.runner.guard_game_focus = True
    s.runner.get_context = lambda: GameContext(observed_at=100, focused=False)
    s.values.update(rune_enabled=True, rune_soul_enabled=True, rune_mana_enabled=True,
                    rune_soul_mode='stop', tab_enabled=True)
    with patch('src.managers.bot_runner.screen_reader.read_region') as read:
        s.runner.tick()
    read.assert_not_called()
    assert s.runner.phase.id == 'runemaking'
    assert s.events == ['tab']


def test_pending_fishing_click_waits_while_tibia_is_unfocused(session):
    from src.game_context import GameContext
    s = session
    s.values['fish_enabled'] = True
    s.runner.guard_game_focus = True
    context = GameContext(observed_at=100, focused=True, turn_ready=True)
    s.runner.get_context = lambda: context
    s.runner.tick()
    assert s.events == ['rod']
    s.clock[0] = 100.3
    context = GameContext(observed_at=100.3, focused=False)
    s.runner.tick()
    assert s.events == ['rod']
    assert s.features.fishing_bot.input_pending
    context = GameContext(observed_at=100.3, focused=True, turn_ready=True)
    s.runner.tick()
    assert s.events == ['rod', 'water']


def test_abandoned_chat_draft_cannot_deadlock_rune_ring_or_food_function_keys(session):
    from src.game_context import GameContext
    s = session
    s.runner.activity.waiting_for_draft = True
    s.runner.get_context = lambda: GameContext(observed_at=s.clock[0], focused=True,
                                               input_monitoring=True, turn_ready=True,
                                               chat_ready=True, chat_draft='#s')
    s.values.update(food_enabled=True, rune_enabled=True, ring_enabled=True)
    s.runner.tick()
    s.clock[0] += 0.1
    s.runner.tick()
    assert s.events == ['food', 'rune']
    assert s.rings.run_cycle.call_count == 2
    assert s.runner.activity.waiting_for_draft
    assert not s.runner.activity.input_pending
    snapshot = s.runner.diagnostic_snapshot()
    assert snapshot['draft_pending']
    assert snapshot['last_input_seconds_ago']['rune'] == 0


@pytest.mark.parametrize('key', ['enter', 'a', 'ctrl+v', 'space'])
def test_abandoned_chat_draft_never_gets_submitted_or_edited_by_routine_keys(session, key):
    s = session
    s.runner.activity.waiting_for_draft = True
    s.values.update(rune_enabled=True, rune_key=key, fish_enabled=True, fish_key='0')
    for _ in range(5):
        s.runner.tick()
    assert s.events == []
    assert s.runner.activity.waiting_for_draft
    assert 'Clear the chat draft' in s.runner.status_snapshot()['rune']


def test_confirmed_reading_needs_two_agreeing_captures():
    reading = ConfirmedReading(2)
    assert reading.update(120) == (None, True)       # first sighting: wait
    assert reading.update(120) == (120, False)       # confirmed
    assert reading.update(119) == (120, True)        # new number: keep 120 until confirmed
    assert reading.update(777) == (120, True)        # a one-frame glitch restarts confirmation
    assert reading.update(119) == (120, True)
    assert reading.update(119) == (119, False)
    assert reading.update(None) == (None, False)     # unreadable: forget at once


def test_runner_waits_for_second_soul_capture_before_acting(session):
    s = session
    enable_soul_guard(s)
    s.runner.soul_reading = ConfirmedReading(2)
    with patch('src.managers.bot_runner.screen_reader.read_region', return_value=(0, 'match', 1)):
        s.runner.tick()
        assert s.runner.soul_state == 'unchecked'    # one capture of a low soul is not enough
        s.clock[0] = 101
        s.runner.tick()
    assert s.runner.phase.id == 'low_soul'
    s.features.make_rune.assert_not_called()


def test_regenerating_mana_is_trusted_and_a_cast_is_confirmed():
    """Live regression: exact agreement never happened while mana regenerated,
    so spells paused with "no mana decrease confirmed" although the cast worked."""
    from tools.replay_mana import replay
    casts, paused, _ = replay(seconds=70)
    assert casts >= 2
    assert not paused


def test_mana_reading_tolerates_regeneration_but_not_glitches():
    reading = ConfirmedReading(2, tolerance=50)
    assert reading.update(600) == (None, True)
    assert reading.update(608) == (608, False)     # regenerating: close enough to agree
    assert reading.update(616) == (616, False)     # small change from trusted value: at once
    assert reading.update(90) == (616, True)       # a cast or a misread: wait for the next capture
    assert reading.update(98) == (98, False)       # it agrees: the drop is real
    assert reading.update(999) == (98, True)       # one glitched frame
    assert reading.update(106) == (106, False)     # back near the trusted value: glitch ignored


def test_time_away_from_the_game_does_not_count_as_no_mana_drop(session):
    """Live regression: cast, switch to another app for 14 s, come back. The
    first capture back showed the drop but was judged before confirmation."""
    s = session
    enable_mana(s, cost=530)
    s.runner.mana_reading = ConfirmedReading(2, tolerance=50)
    mana = [600]
    with patch('src.managers.bot_runner.screen_reader.read_region', side_effect=lambda *args: (mana[0], 'match', 3)):
        for step in range(4):
            s.clock[0] = 100 + step * 0.5
            s.runner.tick()
        assert s.features.make_rune.call_count == 1
        mana[0] = None                  # another app covers Tibia: nothing readable
        for step in range(28):
            s.clock[0] = 102 + step * 0.5
            s.runner.tick()
        mana[0] = 120                   # back in the game: the cast had spent mana
        for step in range(3):
            s.clock[0] = 116 + step * 0.5
            s.runner.tick()
    assert not s.runner.mana_fault
    assert s.runner.awaiting_mana is None


def test_no_rune_for_stall_minutes_takes_ring_off_until_next_rune(session):
    s = session
    s.values.update(rune_enabled=True, ring_enabled=True, ring_stall_minutes=4, ring_unequip_key='F12',
                    rune_soul_enabled=True, rune_soul_mode='wait', rune_soul_minimum=3,
                    soul_region={'left': 1, 'top': 2, 'width': 20, 'height': 12})
    s.rings.remove_cycle.return_value = False
    soul = [0]                                           # low soul: runes wait, nothing is cast
    with patch('src.managers.bot_runner.screen_reader.read_region', side_effect=lambda *a: (soul[0], 'ok', 1)):
        s.runner.tick()
        assert not s.runner.ring_stalled
        s.rings.run_cycle.assert_called()
        s.clock[0] = 100 + 4 * 60                        # 4 minutes without a rune
        s.rings.run_cycle.reset_mock()
        s.runner.tick()                                  # notices the stall
        s.runner.tick()
        assert s.runner.ring_stalled
        assert s.rings.remove_cycle.call_args.args[0] == 'F12'   # the unequip hotkey, not the equip one
        s.rings.run_cycle.assert_not_called()            # no putting rings back on
        soul[0] = 10                                     # soul back: a rune is cast
        for step in range(1, 4):
            s.clock[0] = 341 + step
            s.runner.tick()
    s.features.make_rune.assert_called()
    assert not s.runner.ring_stalled
    s.rings.run_cycle.assert_called()                    # replenishment resumed


def test_rings_without_rune_making_never_stall(session):
    s = session
    s.values.update(ring_enabled=True, rune_enabled=False)
    s.clock[0] = 100 + 3600
    s.runner.tick()
    assert not s.runner.ring_stalled
    s.rings.remove_cycle.assert_not_called()


def test_stall_without_unequip_hotkey_presses_nothing(session):
    """Live: the equip hotkey does not take the ring off in this client."""
    s = session
    s.values.update(rune_enabled=True, ring_enabled=True, ring_stall_minutes=4, ring_unequip_key='',
                    rune_soul_enabled=True, rune_soul_mode='wait', rune_soul_minimum=3,
                    soul_region={'left': 1, 'top': 2, 'width': 20, 'height': 12})
    with patch('src.managers.bot_runner.screen_reader.read_region', return_value=(0, 'ok', 1)):
        s.runner.tick()
        s.clock[0] = 100 + 4 * 60
        s.rings.run_cycle.reset_mock()
        for _ in range(3):
            s.runner.tick()
    assert s.runner.ring_stalled
    s.rings.remove_cycle.assert_not_called()
    s.rings.run_cycle.assert_not_called()


def test_refused_cast_is_retried_automatically_with_back_off(session):
    """Live: the game refused casts (mana stayed full) and spells waited 28 min for a click."""
    s = session
    enable_mana(s, cost=530)
    with patch('src.managers.bot_runner.screen_reader.read_region', return_value=(1530, 'match', 4)):
        def run(until):
            while s.clock[0] < until:
                s.runner.tick()
                s.clock[0] += 0.5
        run(110)
        assert s.features.make_rune.call_count == 1 and s.runner.mana_fault
        run(170)                                         # 1 minute later: tries again by itself
        assert s.features.make_rune.call_count == 2
        run(285)                                         # refused again: no try within 2 minutes
        assert s.features.make_rune.call_count == 2
        run(300)
        assert s.features.make_rune.call_count == 3
        assert s.runner.spell_failures == 3                # refused a third time...
        assert 230 < s.runner.spell_retry_at - s.clock[0] <= 240   # ...so the next try waits 4 minutes


def test_refused_cast_and_input_errors_are_reported_as_incidents(session):
    """Pauses and errors leave a report (screenshot + state) to see why later."""
    s = session
    incidents = []
    s.runner.on_incident = lambda reason, kind, details: incidents.append((kind, reason, details))
    enable_mana(s)
    with patch('src.managers.bot_runner.screen_reader.read_region', return_value=(500, 'match', 3)):
        for step in range(13):
            s.clock[0] = 100 + step * 0.5
            s.runner.tick()
    assert [kind for kind, _, _ in incidents] == ['spells_paused']
    assert incidents[0][2]['mana']['fault'] is True     # the bot's state goes into the report
    s.runner.report_error('ring', OSError('capture failed'), now=200)
    assert incidents[-1][0] == 'error_ring' and 'capture failed' in incidents[-1][1]


def test_a_failing_incident_hook_never_stops_the_bot(session):
    s = session
    s.runner.on_incident = Mock(side_effect=RuntimeError('disk full'))
    s.runner.report_error('food', OSError('x'), now=100)     # must not raise
    assert s.runner.errors['food'] == 'x'


@pytest.mark.parametrize('sleep_enabled', [False, True])
def test_session_timer_puts_the_mac_to_sleep_only_when_chosen(session, sleep_enabled):
    s = session
    s.features.sleep_computer = Mock(return_value='Mac put to sleep after the logout')
    s.values.update(timer_enabled=True, logout_timer_minutes=1, timer_sleep_enabled=sleep_enabled)
    s.clock[0] = 100 + 61
    s.runner.tick()
    s.features.timed_logout.assert_called_once()
    assert s.stop.is_set()
    assert s.features.sleep_computer.called is sleep_enabled


def relog_session(s, state):
    s.features.controls = Mock()
    s.runner.relogger = __import__('src.relogin', fromlist=['Relogger']).Relogger(
        s.features.controls.press, Mock(return_value=True), s.runner.log, s.runner._incident,
        game_state=lambda: state[0],
        clock=lambda: s.clock[0])
    return s


def test_out_of_game_sends_no_game_input_and_skips_danger_checks(session):
    state = [{'pid': 1, 'title': 'Tibia', 'in_game': False}]
    s = relog_session(session, state)
    s.values.update(food_enabled=True, rune_enabled=True, logout_enabled=True)
    for i in range(5):
        s.clock[0] = 100 + i * 3
        s.runner.tick()
    assert s.events == []
    s.features.check_safety.assert_not_called()
    state[0] = {'pid': 1, 'title': 'Tibia - Knight', 'in_game': True}
    for i in range(5):
        s.clock[0] = 120 + i * 3
        s.runner.tick()
    s.features.check_safety.assert_called()
    assert 'food' in s.events


def test_timer_sends_no_logout_keys_when_already_out_of_game(session):
    state = [{'pid': 1, 'title': 'Tibia', 'in_game': False}]
    s = relog_session(session, state)
    s.values.update(timer_enabled=True, logout_timer_minutes=1)
    s.clock[0] = 100
    s.runner.tick()
    s.clock[0] = 100 + 61
    s.runner.tick()
    assert s.stop.is_set()
    s.features.timed_logout.assert_not_called()


def boots_session(s, worn):
    from src.auto_boots import BootsWatch
    template = __import__('PIL.Image', fromlist=['Image']).new('RGB', (64, 64), (120, 60, 200))
    other = __import__('PIL.Image', fromlist=['Image']).new('RGB', (64, 64), (30, 30, 30))
    s.runner.boots = BootsWatch(capture=lambda region: template if worn[0] else other,
                                load=lambda region: template)
    s.values.update(boots_enabled=True, boots_swap_enabled=False,
                    boots_region={'left': 1598, 'top': 260, 'width': 32, 'height': 32})
    return s


def test_worn_boots_log_out_after_two_matching_checks(session):
    worn = [False]
    s = boots_session(session, worn)
    s.runner.tick()
    s.clock[0] += 10
    s.runner.tick()
    assert not s.stop.is_set()
    worn[0] = True
    s.clock[0] += 10
    s.runner.tick()
    assert not s.stop.is_set()          # one match is not enough
    s.clock[0] += 5
    s.runner.tick()
    assert not s.stop.is_set()          # next check is 10 s later
    s.clock[0] += 5
    s.runner.tick()
    assert s.stop.is_set()
    s.features.timed_logout.assert_called_once()


def test_worn_boots_follow_the_timer_sleep_choice(session):
    s = boots_session(session, [True])
    s.features.sleep_computer = Mock(return_value='slept')
    s.values.update(timer_sleep_enabled=True)
    s.runner.tick()
    s.clock[0] += 10
    s.runner.tick()
    s.features.sleep_computer.assert_called_once()


def test_boots_are_not_checked_while_out_of_game(session):
    s = relog_session(boots_session(session, [True]), [{'pid': 1, 'title': 'Tibia', 'in_game': False}])
    for i in range(5):
        s.clock[0] = 100 + i * 10
        s.runner.tick()
    assert not s.stop.is_set()
    s.features.timed_logout.assert_not_called()


def test_disabled_boots_never_log_out(session):
    s = boots_session(session, [True])
    s.values.update(boots_enabled=False)
    for i in range(5):
        s.clock[0] = 100 + i * 10
        s.runner.tick()
    assert not s.stop.is_set()


def bed_session(s, works):
    s.features.bed_logout = Mock(return_value=works)
    s.values.update(timer_enabled=True, logout_timer_minutes=1, bed_training_enabled=True,
                    bed_region={'left': 675, 'top': 415, 'width': 30, 'height': 30})
    s.clock[0] = 100 + 61
    s.runner.tick()
    return s


def test_session_end_trains_in_bed_instead_of_cmd_l(session):
    s = bed_session(session, True)
    s.features.bed_logout.assert_called_once()
    assert s.features.bed_logout.call_args.args[0] == (690, 430)
    s.features.timed_logout.assert_not_called()
    assert s.stop.is_set()


def test_failed_bed_falls_back_to_cmd_l(session):
    s = bed_session(session, False)
    s.features.timed_logout.assert_called_once()


def test_bed_unticked_uses_cmd_l(session):
    session.values.update(bed_training_enabled=False)
    s = session
    s.features.bed_logout = Mock()
    s.values.update(timer_enabled=True, logout_timer_minutes=1)
    s.clock[0] = 100 + 61
    s.runner.tick()
    s.features.bed_logout.assert_not_called()
    s.features.timed_logout.assert_called_once()


def test_bed_ticked_without_a_bed_logs_and_uses_cmd_l(session):
    s = session
    s.features.bed_logout = Mock()
    s.values.update(timer_enabled=True, logout_timer_minutes=1, bed_training_enabled=True, bed_region=None)
    s.clock[0] = 100 + 61
    s.runner.tick()
    s.features.bed_logout.assert_not_called()
    s.features.timed_logout.assert_called_once()
    assert any('no bed selected' in str(c.args[0]) for c in s.runner.log.call_args_list)


def winddown_session(s, soul):
    """Worn boots, alternate-spell runes, a ring with an unequip hotkey, soul read from soul[0]."""
    boots_session(s, [True])
    enable_soul_guard(s, 'alternate')
    s.values.update(ring_unequip_key='F12', boots_soul_target=200)
    s.rings.remove_cycle.return_value = False
    s.runner.on_incident = Mock()
    reader = patch('src.managers.bot_runner.screen_reader.read_region', side_effect=lambda *a: (soul[0], 'ok', 1))
    reader.start()
    return s, reader


def test_worn_boots_switch_to_alternate_spell_drop_ring_and_wait_for_soul(session):
    soul = [150]
    s, reader = winddown_session(session, soul)
    try:
        s.runner.tick()                                   # first worn match; soul 150: a real rune
        assert s.features.make_rune.call_args.args[0] == 'f5'
        s.clock[0] = 110
        s.runner.tick()                                   # second match: wind-down instead of logout
        assert s.runner.phase.id == 'winding_down' and not s.stop.is_set()
        for step in range(1, 4):
            s.clock[0] = 110 + step
            s.runner.tick()
        assert s.runner.ring_stalled                      # ring off at once, not after 4 min
        assert s.rings.remove_cycle.call_args.args[0] == 'F12'
        s.rings.run_cycle.reset_mock()
        assert s.features.make_rune.call_args.args[0] == 'f6'   # no-soul spell even with soul 150
        soul[0] = 199
        for step in range(4, 30):
            s.clock[0] = 110 + step
            s.runner.tick()
        assert not s.stop.is_set()
        assert 'soul 199/200' in s.runner.status_snapshot()['boots']
        assert all(c.args[0] == 'f6' for c in s.features.make_rune.call_args_list[1:])
        s.rings.run_cycle.assert_not_called()
        soul[0] = 200
        for step in range(30, 33):
            s.clock[0] = 110 + step
            s.runner.tick()
    finally:
        reader.stop()
    assert s.stop.is_set()
    s.features.timed_logout.assert_called_once()
    kinds = [c.args[1] for c in s.runner.on_incident.call_args_list]
    assert 'rune_stall' not in kinds and 'soul_unreadable' not in kinds


def test_worn_boots_log_out_anyway_when_soul_stays_unreadable(session):
    soul = [None]
    s, reader = winddown_session(session, soul)
    try:
        s.runner.tick()
        s.clock[0] = 110
        s.runner.tick()
        assert s.runner.phase.id == 'winding_down'
        s.clock[0] = 111
        s.runner.tick()
        s.clock[0] = 110 + 599
        s.runner.tick()
        assert not s.stop.is_set()
        s.clock[0] = 110 + 601
        s.runner.tick()
    finally:
        reader.stop()
    assert s.stop.is_set()
    s.features.timed_logout.assert_called_once()


def test_worn_boots_without_soul_wait_log_out_at_once(session):
    s, reader = winddown_session(session, [10])
    s.values.update(boots_soul_wait_enabled=False)
    try:
        s.runner.tick()
        s.clock[0] = 110
        s.runner.tick()
    finally:
        reader.stop()
    assert s.runner.phase.id != 'winding_down'
    assert s.stop.is_set()
    s.features.timed_logout.assert_called_once()


def test_turning_boots_off_cancels_the_soul_wait(session):
    s, reader = winddown_session(session, [150])
    try:
        s.runner.tick()
        s.clock[0] = 110
        s.runner.tick()
        assert s.runner.phase.id == 'winding_down'
        s.values.update(boots_enabled=False)
        s.clock[0] = 111
        s.runner.tick()
    finally:
        reader.stop()
    assert s.runner.phase.id != 'winding_down'
    assert not s.stop.is_set()


def test_alternate_spell_alone_does_not_keep_the_ring_on(session):
    """Rings serve rune making: soul low for the stall time takes the ring off, quietly."""
    s = session
    enable_soul_guard(s, 'alternate')
    s.values.update(ring_stall_minutes=4, ring_unequip_key='F12', rune_fallback_interval=30)
    s.rings.remove_cycle.return_value = False
    s.runner.on_incident = Mock()
    with patch('src.managers.bot_runner.screen_reader.read_region', return_value=(0, 'ok', 1)):
        for second in range(0, 4 * 60 + 5, 5):
            s.clock[0] = 100 + second
            s.runner.tick()
    assert s.features.make_rune.call_count > 5            # the alternate spell kept going
    assert s.runner.ring_stalled
    assert 'rune_stall' not in [c.args[1] for c in s.runner.on_incident.call_args_list]


def test_tab_switch_waits_for_the_new_tabs_soul_before_casting(session):
    """The next tab is another character: its soul must be read before any spell."""
    s = session
    enable_soul_guard(s)
    s.values.update(ring_enabled=False)
    s.runner.soul_reading = ConfirmedReading(2)
    soul = [50]
    with patch('src.managers.bot_runner.screen_reader.read_region', side_effect=lambda *a: (soul[0], 'ok', 1)):
        for now in (100, 101):
            s.clock[0] = now
            s.runner.tick()
        assert s.events == ['rune']
        s.values['tab_enabled'] = True
        s.clock[0] = 101.1
        s.runner.tick()
        assert s.events == ['rune', 'tab']
        soul[0] = 0
        s.features.make_rune.reset_mock()
        s.runner.next_actions['rune'] = 0
        for step in range(1, 8):
            s.clock[0] = 101.1 + step * 0.5
            s.runner.tick()
    s.features.make_rune.assert_not_called()
    assert s.runner.phase.id == 'low_soul'


def test_soul_read_before_the_boots_wore_out_does_not_end_the_wait(session):
    """A rune cast just before used soul: 200 was true a second ago, 198 is true now."""
    soul = [200]
    s, reader = winddown_session(session, soul)
    s.runner.soul_reading = ConfirmedReading(2)
    try:
        for now in (100, 101, 102, 109.5):
            s.clock[0] = now
            s.runner.tick()
        assert s.runner.soul_value == 200
        soul[0] = 198
        for now in (110, 110.1, 111, 112):
            s.clock[0] = now
            s.runner.tick()
        assert s.runner.phase.id == 'winding_down'
        assert s.runner.soul_value == 198
    finally:
        reader.stop()
    assert not s.stop.is_set()


def saved_flow_runner(s, flow, **values):
    from src.flow import to_dict
    s.values.update(flow=to_dict(flow), **values)
    s.runner = BotRunner(s.features, s.rings, lambda: s.values, lambda: set(FEATURES), s.stop, Mock(),
                         clock=lambda: s.clock[0], confirmations=1)
    return s


def test_saved_flow_fishes_only_while_waiting_for_mana(session):
    """A routine the cards cannot describe: cast at 300 mana, fish until there is 300 again."""
    from src.flow import Condition, Flow, Phase, Spell, Transition
    flow = Flow('cast', (Phase('cast', 'Casting', Spell('f5', mana=100), paused=('fish',)),
                         Phase('fish', 'Fishing', ring='off')),
                (Transition('cast', 'fish', (Condition('mana', '<', 100),)),
                 Transition('fish', 'cast', (Condition('mana', '>=', 300),))))
    region = {'left': 1, 'top': 2, 'width': 20, 'height': 12}
    s = saved_flow_runner(session, flow, rune_enabled=True, fish_enabled=True, mana_region=region)
    mana = [150]
    with patch('src.managers.bot_runner.screen_reader.read_region', side_effect=lambda *a: (mana[0], 'ok', 1)):
        s.runner.tick()
        assert s.events == ['rune'] and s.runner.phase.id == 'cast'
        mana[0] = 50
        for now in (100.5, 100.6, 100.9):
            s.clock[0] = now
            s.runner.tick()
        assert s.runner.phase.id == 'fish' and s.events == ['rune', 'rod', 'water']
        mana[0] = 299
        s.clock[0] = 103
        s.runner.tick()
        assert s.events.count('rune') == 1
        mana[0] = 300
        s.features.fishing_bot.cancel()
        for now in (104, 104.1, 104.2, 104.7, 104.8):
            s.clock[0] = now
            s.runner.tick()
    assert s.runner.phase.id == 'cast' and s.events.count('rune') == 2
    assert s.runner.status_snapshot()['flow']['label'] == 'Casting'


def test_broken_flow_edit_keeps_the_running_one(session):
    from src.flow import Flow, Phase, Spell
    s = saved_flow_runner(session, Flow('only', (Phase('only', 'Only', Spell('f7', interval=5)),)), rune_enabled=True)
    s.runner.tick()
    s.values['flow'] = {**s.values['flow'], 'initial': 'gone'}
    s.clock[0] = 106
    s.runner.tick()
    assert [c.args[0] for c in s.features.make_rune.call_args_list] == ['f7', 'f7']
    assert "'gone' does not exist" in s.runner.errors['flow']


def test_ring_policy_on_keeps_the_ring_without_runes(session):
    from src.flow import Flow, Phase
    s = saved_flow_runner(session, Flow('only', (Phase('only', 'Only', ring='on'),)), rune_enabled=True, ring_enabled=True)
    s.clock[0] = 100 + 3600
    s.runner.tick()
    assert not s.runner.ring_stalled
    s.rings.run_cycle.assert_called()


def test_no_phase_can_hold_back_the_danger_logout(session):
    from src.flow import PAUSABLE, Flow, Phase
    s = saved_flow_runner(session, Flow('only', (Phase('only', 'Only', paused=PAUSABLE),)), logout_enabled=True)
    s.features.check_safety.return_value = True
    s.runner.tick()
    assert s.stop.is_set()


def test_session_time_ends_the_session_while_logged_out_but_soul_waits_do_not(session):
    soul = [None]
    s, reader = winddown_session(session, soul)
    state = [{'pid': 1, 'title': 'Tibia', 'in_game': True}]
    relog_session(s, state)
    try:
        for now in (100, 110, 111):
            s.clock[0] = now
            s.runner.tick()
        assert s.runner.phase.id == 'winding_down'
        state[0] = {'pid': 1, 'title': 'Tibia', 'in_game': False}
        for now in (120, 130, 140, 1400):
            s.clock[0] = now
            s.runner.tick()
        assert not s.stop.is_set()                        # 20 min logged out is not "unreadable for 10 min"
        s.values.update(timer_enabled=True, logout_timer_minutes=1)
        s.clock[0] = 1401
        s.runner.tick()
    finally:
        reader.stop()
    assert s.stop.is_set()


def test_mana_a_rule_waits_for_is_read_even_while_runes_are_paused(session):
    """Otherwise a fishing phase that pauses Runes could never notice that mana is back."""
    from src.flow import Condition, Flow, Phase, Spell, Transition
    flow = Flow('fish', (Phase('fish', 'Fishing', paused=('rune',)), Phase('cast', 'Casting', Spell('f5', mana=100))),
                (Transition('fish', 'cast', (Condition('mana', '>=', 300),)),
                 Transition('cast', 'fish', (Condition('mana', '<', 100),))))
    s = saved_flow_runner(session, flow, rune_enabled=True, mana_region={'left': 1, 'top': 2, 'width': 20, 'height': 12})
    with patch('src.managers.bot_runner.screen_reader.read_region', return_value=(300, 'ok', 1)):
        for now in (100, 100.6):
            s.clock[0] = now
            s.runner.tick()
    assert s.runner.phase.id == 'cast' and s.events == ['rune']

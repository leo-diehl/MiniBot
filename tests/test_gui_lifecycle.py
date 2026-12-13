"""Session controls must not start a cancelled or newly invalid session."""

import threading
from types import SimpleNamespace
from unittest.mock import Mock
import queue

from src.gui import MiniBotGUI, FEATURE_NAMES


def test_stop_cancels_pending_startup():
    ui = SimpleNamespace(
        _start_job='countdown-job', after_cancel=Mock(), log=Mock(),
        _stop_event=threading.Event(), bot_running=False, _worker=None,
        _show_stopped=Mock(),
    )
    MiniBotGUI.stop_bot(ui)
    ui.after_cancel.assert_called_once_with('countdown-job')
    assert ui._start_job is None
    assert ui._stop_event.is_set()
    ui._show_stopped.assert_called_once()


def test_stop_does_not_allow_restart_until_worker_finishes():
    worker = Mock()
    worker.is_alive.return_value = True
    ui = SimpleNamespace(
        _start_job=None, _stop_event=threading.Event(), bot_running=True, _runner=Mock(),
        _worker=worker, session_status=Mock(), start_button=Mock(), _show_stopped=Mock(),
    )
    MiniBotGUI.stop_bot(ui)
    assert ui._stop_event.is_set()
    assert not ui.bot_running
    ui.start_button.configure.assert_called_once_with(state='disabled')
    ui._show_stopped.assert_not_called()


def test_startup_revalidates_edits_made_during_countdown():
    ui = SimpleNamespace(flush_settings=Mock(return_value=False), _show_stopped=Mock())
    MiniBotGUI.launch_bot_thread(ui)
    ui._show_stopped.assert_called_once()


def test_startup_cancels_if_all_features_were_disabled_during_countdown():
    ui = SimpleNamespace(
        flush_settings=Mock(return_value=True), _show_stopped=Mock(), log=Mock(),
        runtime_settings={f'{feature}_enabled': False for feature in FEATURE_NAMES},
    )
    MiniBotGUI.launch_bot_thread(ui)
    ui._show_stopped.assert_called_once()
    assert 'cancelled' in ui.log.call_args.args[0]


def test_invalid_disabled_rune_settings_do_not_block_food_startup():
    from copy import deepcopy
    from types import MethodType
    from src.managers.settings_manager import DEFAULTS
    values = deepcopy(DEFAULTS)
    values.update(food_enabled=True, foods=[{'key': 'f9', 'region': None}])
    ui = SimpleNamespace(
        bot_running=False, _start_job=None, _worker=None, _operation_cancel=None, _teacher_window=None,
        flush_settings=Mock(return_value=True), runtime_settings=values,
        _errors={'rune_interval': 'Enter a whole number greater than 0'},
        _valid_key=MiniBotGUI._valid_key, start_button=Mock(), stop_button=Mock(),
        log=Mock(), _countdown=Mock(),
    )
    ui._feature_issue = MethodType(MiniBotGUI._feature_issue, ui)
    ui._flow_issues = MethodType(MiniBotGUI._flow_issues, ui)
    ui._areas_in_use = MethodType(MiniBotGUI._areas_in_use, ui)
    ui._area_window_issues = MethodType(MiniBotGUI._area_window_issues, ui)
    ui.start_issues = MethodType(MiniBotGUI.start_issues, ui)
    MiniBotGUI.start_bot(ui)
    ui._countdown.assert_called_once_with(5)


def test_cancelled_capture_result_does_not_replace_reference():
    ui = SimpleNamespace(_operation_current=Mock(return_value=False), _show_preview=Mock())
    MiniBotGUI._ring_capture_result(ui, 1, Mock(), 1.0, (1, 2, 32, 32))
    ui._show_preview.assert_not_called()


def test_disabled_activity_keeps_observing_until_interrupted_draft_is_cleared():
    ui = SimpleNamespace(
        _closing=False, bot_running=True,
        runtime_settings={'dance_enabled': False, 'chat_enabled': False},
        _runner=SimpleNamespace(activity=SimpleNamespace(input_pending=True)),
        _game_observer=Mock(), _next_context_poll=0,
        _events=queue.Queue(), after=Mock(), _drain_events=Mock(), log=Mock(),
    )
    MiniBotGUI._drain_events(ui)
    ui._game_observer.poll.assert_called_once()


def test_rings_observe_game_focus_even_when_both_activity_features_are_disabled():
    ui = SimpleNamespace(
        _closing=False, bot_running=True,
        runtime_settings={'dance_enabled': False, 'chat_enabled': False, 'ring_enabled': True},
        _runner=SimpleNamespace(activity=SimpleNamespace(input_pending=False, waiting_for_draft=False)),
        _game_observer=Mock(), _next_context_poll=0,
        _events=queue.Queue(), after=Mock(), _drain_events=Mock(), log=Mock(),
    )
    MiniBotGUI._drain_events(ui)
    ui._game_observer.poll.assert_called_once()


def test_areas_picked_on_another_window_size_block_start():
    from copy import deepcopy
    from types import MethodType
    from unittest.mock import patch
    from src.managers.settings_manager import DEFAULTS
    big = {"width": 2560, "height": 1410, "scale": 1.0}
    macbook = {"width": 1710, "height": 1073, "scale": 2}
    values = deepcopy(DEFAULTS)
    values.update(rune_enabled=True, rune_soul_enabled=True,
                  soul_region={"left": 2393, "top": 281, "width": 32, "height": 11, "window": big})
    ui = SimpleNamespace(runtime_settings=values)
    ui._areas_in_use = MethodType(MiniBotGUI._areas_in_use, ui)
    with patch('src.gui.window_signature', return_value=macbook), \
         patch('src.digit_reader.load_models', return_value={}):
        issues = MiniBotGUI._area_window_issues(ui, ["rune"])
    assert any("soul area" in issue and "1710x1073 at 2x" in issue for issue in issues)
    assert any("cannot be read on 2x screens" in issue for issue in issues)
    with patch('src.gui.window_signature', return_value=dict(big)):
        assert MiniBotGUI._area_window_issues(ui, ["rune"]) == []


def test_broken_or_incomplete_saved_flow_blocks_start():
    from copy import deepcopy
    from src.flow import Flow, Phase, Spell, to_dict
    from src.managers.settings_manager import DEFAULTS
    ui = SimpleNamespace(runtime_settings=deepcopy(DEFAULTS), _valid_key=MiniBotGUI._valid_key)
    assert MiniBotGUI._flow_issues(ui) == []
    ui.runtime_settings['flow'] = to_dict(Flow('a', (Phase('a', 'A', Spell('nokey', interval=5)),)))
    assert MiniBotGUI._flow_issues(ui) == ['Flow: turn on Runes (Activities page)', "Flow: A: 'nokey' is not a valid hotkey"]
    ui.runtime_settings['flow'] = {'version': 1}
    assert 'does not exist' in MiniBotGUI._flow_issues(ui)[0]


def test_unfinished_draft_blocks_start_even_when_an_older_flow_is_fine():
    from copy import deepcopy
    from src.flow import Flow, Phase, to_dict
    from src.managers.settings_manager import DEFAULTS
    good = to_dict(Flow('a', (Phase('a', 'A'),)))
    ui = SimpleNamespace(runtime_settings={**deepcopy(DEFAULTS), 'flow': good, 'flow_draft': {**good, 'initial': 'x'},
                                           'flow_custom': True}, _valid_key=MiniBotGUI._valid_key)
    assert "'x' does not exist" in MiniBotGUI._flow_issues(ui)[0]


def test_custom_flow_replaces_the_runes_cards_own_checks():
    from copy import deepcopy
    from src.managers.settings_manager import DEFAULTS
    ui = SimpleNamespace(runtime_settings=deepcopy(DEFAULTS), _errors={}, _valid_key=MiniBotGUI._valid_key)
    assert MiniBotGUI._feature_issue(ui, 'rune') == 'Add a hotkey'
    ui.runtime_settings['flow_custom'] = True
    assert MiniBotGUI._feature_issue(ui, 'rune') is None


def test_timer_card_says_when_a_custom_flow_ignores_it():
    from src.flow import ANY, Condition, Flow, Phase, Transition, to_dict
    phases = (Phase('a', 'A'), Phase('end', 'End', ends_session=True))
    ui = SimpleNamespace(runtime_settings={'flow': to_dict(Flow('a', phases[:1])), 'timer_enabled': True})
    text, ready = MiniBotGUI._custom_flow_status(ui, 'timer', 'Configured', True, running=False)
    assert 'does nothing' in text and not ready
    timed = Flow('a', phases, (Transition(ANY, 'end', (Condition('session_minutes', '>=', 60),)),))
    ui.runtime_settings['flow'] = to_dict(timed)
    assert MiniBotGUI._custom_flow_status(ui, 'timer', 'Configured', True, running=False)[1]


def test_features_the_flow_stopped_are_switched_off_with_the_reason():
    switches = {f'{feature}_enabled': Mock() for feature in FEATURE_NAMES}
    ui = SimpleNamespace(variables=switches, flush_settings=Mock(), stop_bot=Mock(), _render_statuses=Mock(), _unticked={},
                         runtime_settings={f'{feature}_enabled': feature == 'food' for feature in FEATURE_NAMES})
    MiniBotGUI._untick_features(ui, ('rune', 'ring'), 'soul is low')
    switches['rune_enabled'].set.assert_called_once_with(False)
    switches['food_enabled'].set.assert_not_called()
    assert ui._unticked['ring'] == 'Stopped because soul is low. Enable again when ready.'
    ui.stop_bot.assert_not_called()

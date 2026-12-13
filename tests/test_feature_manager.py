"""Feature Manager unit testing"""

from types import SimpleNamespace
from unittest.mock import patch
from unittest.mock import Mock, call
from src.auto_logout import Logout
from src.managers.feature_manager import FeatureManager


def test_eat_food():
    """Tests AutoFood feature"""
    fm = FeatureManager()

    with patch("src.managers.feature_manager.pyautogui.press") as mock_press:
        fm.eat_food("f1")

        mock_press.assert_called_once_with("f1")


def test_make_rune():
    """Tests RuneMaker feature"""
    fm = FeatureManager()

    with patch("src.managers.feature_manager.pyautogui.press") as mock_press:
        fm.make_rune("f2")

        mock_press.assert_called_once_with("f2")


def test_make_rune_lowercase():
    """Tests RuneMaker lowercase feature"""
    fm = FeatureManager()

    with patch("src.managers.feature_manager.pyautogui.press") as mock_press:
        fm.make_rune("F5")

        mock_press.assert_called_once_with("f5")


def test_make_rune_strip_spaces():
    """Tests RuneMaker strip spaces feature"""
    fm = FeatureManager()

    with patch("src.managers.feature_manager.pyautogui.press") as mock_press:
        fm.make_rune("  f6  ")

        mock_press.assert_called_once_with("f6")


def test_timer_not_expired():
    """Tests logout timer before the time limit"""
    fm = FeatureManager()

    assert not fm.timer_expired(1000, 30, 1000 + 29 * 60)


def test_timer_expired():
    """Tests logout timer at the time limit"""
    fm = FeatureManager()

    assert fm.timer_expired(1000, 30, 1000 + 30 * 60)


def test_logout_off_macos_keeps_ctrl_l_and_confirm():
    controls = Mock()
    bot = Logout(controls=controls)
    with patch("src.auto_logout.time.sleep"):
        assert bot.logout("t", platform="win32")
    controls.hotkey.assert_called_once_with("ctrl", "l")
    assert controls.press.call_count == 2


def test_timed_logout_returns_the_result():
    fm = FeatureManager()
    fm.logout_bot.logout = Mock(return_value=False)
    assert fm.timed_logout() is False


def test_mac_logout_is_cmd_l_without_enter_and_retries_until_out():
    """Ctrl+L does nothing in Tibia for macOS; Enter afterwards would log back in."""
    controls = Mock()
    bot = Logout(controls=controls)
    states = iter([{'in_game': True}] * 20 + [{'in_game': False}])
    assert bot.logout("t", game_state=lambda: next(states), platform="darwin", sleep=lambda s: None)
    assert controls.hotkey.call_args_list == [call("command", "l")] * 2
    controls.press.assert_not_called()


def test_mac_logout_reports_failure():
    controls = Mock()
    bot = Logout(controls=controls)
    assert not bot.logout("t", game_state=lambda: {'in_game': True}, platform="darwin", sleep=lambda s: None)
    assert controls.hotkey.call_count == 3


def test_the_last_logout_is_patient_and_brings_tibia_to_the_front(monkeypatch):
    """Tibia refuses for a minute after a fight, and another app would get the Cmd+L."""
    done = []
    fm = FeatureManager(controls=SimpleNamespace(hotkey=lambda *keys: done.append('logout')))
    monkeypatch.setattr('src.managers.feature_manager.bring_game_to_front', lambda: done.append('front'))
    monkeypatch.setattr('src.auto_logout.time.sleep', lambda seconds: None)
    monkeypatch.setattr('src.auto_logout.sys.platform', 'darwin')
    states = iter([{'in_game': True}] * 20 * 15 + [None])
    real = fm.logout_bot.logout
    fm.logout_bot.logout = lambda reason, **how: real(reason, game_state=lambda: next(states), platform='darwin', sleep=lambda s: None, **how)
    assert fm.timed_logout()
    assert done == ['front', 'logout'] * 16


def test_random_interval_fixed():
    """Tests interval stays fixed without a higher max"""
    fm = FeatureManager()

    assert fm.random_interval(15, 15) == 15
    assert fm.random_interval(15, 10) == 15


def test_random_interval_in_range():
    """Tests randomized interval stays within range"""
    fm = FeatureManager()

    for _ in range(200):
        assert 10 <= fm.random_interval(10, 20) <= 20


def test_alternate_spell_modifier_hotkey():
    fm = FeatureManager()
    with patch('src.managers.feature_manager.pyautogui.hotkey') as hotkey:
        fm.make_rune(' Ctrl+F6 ')
    hotkey.assert_called_once_with('ctrl', 'f6')


def test_game_features_and_activity_share_the_same_explicit_keyboard_backend():
    import threading
    from copy import deepcopy
    from src.auto_rings import RingBot
    from src.managers.bot_runner import BotRunner
    from src.managers.settings_manager import DEFAULTS
    from tests.cards import Cards
    controls = Mock()
    features = FeatureManager(controls=controls)
    rings = RingBot(controls=controls)
    runner = BotRunner(features, rings, lambda: Cards(deepcopy(DEFAULTS)), lambda: set(),
                       threading.Event(), Mock())
    assert runner.idle.activity.controls is controls
    assert features.logout_bot.controls is controls
    assert rings.controls is controls
    features.make_rune('F11')
    controls.press.assert_called_once_with('f11')


def test_sleep_waits_for_tibia_to_leave_the_game_then_sleeps():
    from unittest.mock import Mock
    from src.managers.feature_manager import FeatureManager
    states = iter([{'in_game': True}, {'in_game': True}, {'in_game': False}])
    clock, run = [0.0], Mock()
    message = FeatureManager(controls=Mock()).sleep_computer(
        game_state=lambda: next(states), sleep=lambda s: clock.__setitem__(0, clock[0] + s),
        run=run, clock=lambda: clock[0])
    assert clock[0] == 2                          # waited for the logout to show
    run.assert_called_once()
    assert run.call_args.args[0] == ['pmset', 'sleepnow']
    assert message == 'Mac put to sleep after the logout'


def test_sleep_still_happens_when_the_logout_is_not_confirmed():
    from unittest.mock import Mock
    from src.managers.feature_manager import FeatureManager
    clock, run = [0.0], Mock()
    message = FeatureManager(controls=Mock()).sleep_computer(
        wait_for_logout=5, game_state=lambda: {'in_game': True},
        sleep=lambda s: clock.__setitem__(0, clock[0] + s), run=run, clock=lambda: clock[0])
    run.assert_called_once()
    assert 'not confirmed' in message

"""Feature Manager unit testing"""

from unittest.mock import patch
from src.managers.feature_manager import FeatureManager


def test_auto_tab():
    """Tests AutoTab feature"""
    fm = FeatureManager()

    with patch("src.managers.feature_manager.pyautogui.hotkey") as mock_hotkey:
        fm.auto_tab()

        mock_hotkey.assert_called_once_with("ctrl", "tab")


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


def test_timed_logout():
    """Tests logout timer logout sequence"""
    fm = FeatureManager()

    with patch("src.auto_logout.pyautogui.hotkey") as mock_hotkey, \
         patch("src.auto_logout.pyautogui.press") as mock_press, \
         patch("src.auto_logout.time.sleep"):
        fm.timed_logout()

        mock_hotkey.assert_called_once_with("ctrl", "l")
        assert mock_press.call_count == 2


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

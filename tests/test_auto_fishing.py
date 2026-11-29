"""Fishing advances without sleeping and owns only the rod-to-water sequence."""

from unittest.mock import patch

from PIL import Image
from src.auto_fishing import FishingBot


def test_stop_after_hotkey_does_not_click_water():
    bot = FishingBot(region=(1, 2, 100, 100))
    bot.cached_tiles = [(20, 30)]
    with patch('src.auto_fishing.pyautogui.press') as press, \
         patch('src.auto_fishing.pyautogui.click') as click:
        assert bot.step('f4', lambda: True, now=0) == 'rod'
        assert bot.input_pending
        bot.step('f4', lambda: False, now=1)
    press.assert_called_once_with('f4')
    click.assert_not_called()
    assert not bot.input_pending


def test_cast_is_split_from_rod_and_yields_between_casts():
    bot = FishingBot(region=(1, 2, 100, 100))
    bot.cached_tiles = [(20, 30), (40, 50)]
    with patch('src.auto_fishing.random.uniform', return_value=0.3), \
         patch('src.auto_fishing.pyautogui.press') as press, \
         patch('src.auto_fishing.pyautogui.click') as click:
        assert bot.step('F4', lambda: True, now=10) == 'rod'
        assert bot.step('F4', lambda: True, now=10.1) is None
        click.assert_not_called()
        assert bot.step('F4', lambda: True, now=10.4) == 'cast'
        assert not bot.input_pending
        assert bot.step('F4', lambda: True, now=10.5) is None
        assert bot.step('F4', lambda: True, now=10.8) == 'rod'
    assert press.call_count == 2
    assert click.call_count == 1


def test_no_water_retry_is_exactly_ten_seconds():
    bot = FishingBot(region=(1, 2, 100, 100))
    with patch.object(bot, '_get_unique_water_tiles', return_value=[]) as scan:
        assert bot.step('f4', lambda: True, now=0) == 'no_water'
        bot.step('f4', lambda: True, now=9.9)
        assert scan.call_count == 1
        bot.step('f4', lambda: True, now=10)
        assert scan.call_count == 2


def test_water_coordinates_match_retina_and_standard_capture():
    bot = FishingBot(region=(10, 20, 256, 256))
    normal = Image.new('RGB', (256, 256), (0, 0, 220))
    retina = normal.resize((512, 512))
    points = bot._get_unique_water_tiles(normal)
    assert len(points) == bot.max_tiles
    assert bot._get_unique_water_tiles(retina) == points

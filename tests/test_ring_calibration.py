"""Area selection must replace and bind the empty reference for that exact crop."""

from pathlib import Path
from unittest.mock import patch

from PIL import Image
import pytest

from src import auto_rings


FIXTURES = Path(__file__).parent / 'fixtures' / 'tibia_stats'
OLD_REGION = (2393, 267, 36, 36)
NEW_REGION = (2395, 271, 29, 29)


@pytest.fixture
def calibration(tmp_path, monkeypatch):
    monkeypatch.setattr(auto_rings, 'TEMPLATE_PATH', str(tmp_path / 'ring.png'))
    with Image.open(FIXTURES / 'empty_ring_reference.png') as original:
        auto_rings.save_empty_slot(original, OLD_REGION)


def test_a_new_picture_is_bound_to_its_own_place(calibration):
    with Image.open(FIXTURES / 'empty_ring_reselected_reference.png') as selected:
        # This is the exact mismatch reported by the user before the fix.
        assert auto_rings.empty_slot_score(selected, auto_rings.load_empty_slot(OLD_REGION)) < auto_rings.EMPTY_THRESHOLD
        auto_rings.save_empty_slot(selected, NEW_REGION)
    taught = auto_rings.load_empty_slot(NEW_REGION)
    assert taught.size == (29, 29) and auto_rings.load_empty_slot(OLD_REGION) is None
    with Image.open(FIXTURES / 'empty_ring_reselected_capture.png') as later:
        assert auto_rings.empty_slot_score(later, taught) >= auto_rings.EMPTY_THRESHOLD


def test_same_pixels_at_different_coordinates_need_new_calibration(calibration):
    assert auto_rings.load_empty_slot(OLD_REGION) is not None
    assert auto_rings.load_empty_slot((2394, 267, 36, 36)) is None


def test_legacy_unbound_reference_cannot_automatically_equip(calibration):
    with Image.open(FIXTURES / 'empty_ring_reference.png') as image:
        auto_rings.save_empty_slot(image)
    assert auto_rings.load_empty_slot() is not None
    assert auto_rings.load_empty_slot(OLD_REGION) is None
    with patch('src.auto_rings.screen_reader.capture_region') as capture, \
         patch('src.auto_rings.pyautogui.press') as press:
        bot = auto_rings.RingBot()
        bot.run_cycle('F10', OLD_REGION, lambda: True, now=0)
        bot.run_cycle('F10', OLD_REGION, lambda: True, now=1)
    capture.assert_not_called()
    press.assert_not_called()


def test_interrupted_png_write_keeps_previous_image_and_region(calibration):
    with Image.open(FIXTURES / 'empty_ring_reselected_reference.png') as selected, \
         patch.object(auto_rings.os, 'replace', side_effect=OSError('interrupted')):
        with pytest.raises(OSError):
            auto_rings.save_empty_slot(selected, NEW_REGION)
    assert auto_rings.load_empty_slot(OLD_REGION) is not None
    assert auto_rings.load_empty_slot(NEW_REGION) is None

"""Ring detection must distinguish a small sprite and never equip on a guess."""

from unittest.mock import Mock, patch
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from src.auto_rings import EMPTY_THRESHOLD, RingBot, empty_slot_match, empty_slot_score, load_empty_slot, save_empty_slot


@pytest.fixture
def empty_slot():
    image = Image.new('RGB', (32, 32), (50, 55, 60))
    ImageDraw.Draw(image).rectangle((0, 0, 31, 31), outline=(90, 95, 100))
    return image


def test_empty_slot_matches_at_retina_scale(empty_slot):
    retina = empty_slot.resize((64, 64), Image.Resampling.NEAREST)
    assert empty_slot_score(retina, empty_slot) >= EMPTY_THRESHOLD


def test_small_ring_is_not_empty(empty_slot):
    occupied = empty_slot.copy()
    ImageDraw.Draw(occupied).ellipse((11, 11, 20, 20), outline=(235, 190, 40), width=2)
    assert empty_slot_score(occupied, empty_slot) < EMPTY_THRESHOLD


def test_unrelated_screen_is_not_empty(empty_slot):
    assert empty_slot_score(Image.new('RGB', (32, 32), 'black'), empty_slot) < EMPTY_THRESHOLD
    assert empty_slot_score(Image.new('RGB', (80, 32), (50, 55, 60)), empty_slot) == 0


def test_reference_is_persisted(tmp_path, monkeypatch, empty_slot):
    monkeypatch.setattr('src.auto_rings.TEMPLATE_PATH', str(tmp_path / 'items' / 'empty.png'))
    assert load_empty_slot() is None
    save_empty_slot(empty_slot)
    assert load_empty_slot().tobytes() == empty_slot.tobytes()


def test_confirms_two_empty_frames_and_waits_before_retry(empty_slot):
    bot = RingBot()
    with patch('src.auto_rings.load_empty_slot', return_value=empty_slot), \
         patch('src.auto_rings.screen_reader.capture_region', return_value=empty_slot) as capture, \
         patch('src.auto_rings.pyautogui.press') as press:
        assert not bot.run_cycle('F8', (1, 2, 32, 32), lambda: True, now=0)
        assert bot.run_cycle('F8', (1, 2, 32, 32), lambda: True, now=1)
        press.assert_called_once_with('f8')
        for now in (1.1, 2, 3, 4, 5):
            assert not bot.run_cycle('F8', (1, 2, 32, 32), lambda: True, now=now)
        assert bot.run_cycle('F8', (1, 2, 32, 32), lambda: True, now=6)
        assert press.call_count == 2
        assert capture.call_count == 7


def test_nonempty_frame_breaks_confirmation(empty_slot):
    occupied = Image.new('RGB', (32, 32), 'red')
    bot = RingBot()
    with patch('src.auto_rings.load_empty_slot', return_value=empty_slot), \
         patch('src.auto_rings.screen_reader.capture_region', side_effect=[empty_slot, occupied, empty_slot, empty_slot]), \
         patch('src.auto_rings.pyautogui.hotkey') as hotkey:
        assert not bot.run_cycle('Ctrl+F8', (1, 2, 32, 32), lambda: True, now=0)
        assert not bot.run_cycle('Ctrl+F8', (1, 2, 32, 32), lambda: True, now=1)
        assert not bot.run_cycle('Ctrl+F8', (1, 2, 32, 32), lambda: True, now=2)
        assert bot.run_cycle('Ctrl+F8', (1, 2, 32, 32), lambda: True, now=3)
        hotkey.assert_called_once_with('ctrl', 'f8')


def test_stop_during_capture_prevents_equip(empty_slot):
    bot = RingBot()
    with patch('src.auto_rings.load_empty_slot', return_value=empty_slot), \
         patch('src.auto_rings.screen_reader.capture_region', return_value=empty_slot), \
         patch('src.auto_rings.pyautogui.press') as press:
        bot.run_cycle('f8', (1, 2, 32, 32), lambda: True, now=0)
        assert not bot.run_cycle('f8', (1, 2, 32, 32), Mock(side_effect=[True, False]), now=1)
        press.assert_not_called()


def test_missing_setup_never_captures_or_presses():
    with patch('src.auto_rings.load_empty_slot', return_value=None), \
         patch('src.auto_rings.screen_reader.capture_region') as capture, \
         patch('src.auto_rings.pyautogui.press') as press:
        bot = RingBot()
        bot.run_cycle('', None, lambda: True, now=0)
        bot.run_cycle('f8', (1, 2, 32, 32), lambda: True, now=1)
        capture.assert_not_called()
        press.assert_not_called()


def test_three_unsuccessful_attempts_pause_until_reset(empty_slot):
    bot = RingBot()
    with patch('src.auto_rings.load_empty_slot', return_value=empty_slot), \
         patch('src.auto_rings.screen_reader.capture_region', return_value=empty_slot), \
         patch('src.auto_rings.pyautogui.press') as press:
        for now in (0, 1, 2, 6, 7, 11, 12, 16, 20, 25):
            bot.run_cycle('f8', (1, 2, 32, 32), lambda: True, now=now)
        assert press.call_count == 3
        assert bot.paused
        assert 'still empty' in bot.status
        bot.reset()
        assert not bot.paused
        bot.run_cycle('f8', (1, 2, 32, 32), lambda: True, now=30)
        bot.run_cycle('f8', (1, 2, 32, 32), lambda: True, now=31)
        assert press.call_count == 4


def test_changed_slot_is_not_reported_as_equipped(empty_slot):
    bot = RingBot()
    other = Image.new('RGB', (32, 32), 'red')
    with patch('src.auto_rings.load_empty_slot', return_value=empty_slot), \
         patch('src.auto_rings.screen_reader.capture_region', side_effect=[empty_slot, empty_slot, other, other]), \
         patch('src.auto_rings.pyautogui.press'):
        for now in (0, 1, 2, 3):
            bot.run_cycle('f8', (1, 2, 32, 32), lambda: True, now=now)
    assert bot.equips.count == 0
    assert 'does not match empty' in bot.status
    assert 'equipped' not in bot.status


def test_focus_lost_during_capture_does_not_mark_three_attempts_as_failed(empty_slot):
    bot = RingBot()
    bot.setup = ('f8', (1, 2, 32, 32))
    bot.template = empty_slot
    bot.equips.count = 3
    bot.empty_frames = 1
    permitted = iter((True, False))
    with patch('src.auto_rings.screen_reader.capture_region', return_value=empty_slot), \
         patch('src.auto_rings.pyautogui.press') as press:
        assert not bot.run_cycle('f8', (1, 2, 32, 32), lambda: next(permitted), now=20)
    assert not bot.paused
    assert bot.equips.count == 3
    assert bot.empty_frames == 1
    press.assert_not_called()


def test_native_empty_capture_matches_saved_reference():
    """Regression: the user's unchanged empty slot used to score 0.975558."""
    fixtures = Path(__file__).parent / 'fixtures' / 'tibia_stats'
    with Image.open(fixtures / 'empty_ring_reference.png') as reference, \
         Image.open(fixtures / 'empty_ring_native_capture.png') as capture:
        assert empty_slot_score(capture, reference) >= EMPTY_THRESHOLD


def test_native_empty_capture_confirms_and_equips_only_after_two_frames():
    fixtures = Path(__file__).parent / 'fixtures' / 'tibia_stats'
    with Image.open(fixtures / 'empty_ring_reference.png') as reference, \
         Image.open(fixtures / 'empty_ring_native_capture.png') as capture, \
         patch('src.auto_rings.load_empty_slot', return_value=reference), \
         patch('src.auto_rings.screen_reader.capture_region', return_value=capture), \
         patch('src.auto_rings.pyautogui.press') as press:
        bot = RingBot()
        assert not bot.run_cycle('F10', (1, 2, 36, 36), lambda: True, now=0)
        press.assert_not_called()
        assert bot.run_cycle('F10', (1, 2, 36, 36), lambda: True, now=1)
        press.assert_called_once_with('f10')


@pytest.mark.parametrize('colour', [(70, 75, 80), (120, 120, 120), (235, 190, 40), (80, 40, 130)])
def test_capture_noise_tolerance_still_rejects_occupied_slots(empty_slot, colour):
    occupied = empty_slot.copy()
    ImageDraw.Draw(occupied).ellipse((9, 9, 22, 22), outline=colour, width=2)
    assert empty_slot_score(occupied, empty_slot) < EMPTY_THRESHOLD


def test_live_failed_empty_capture_is_a_one_pixel_alignment_error():
    """The unchanged empty slot failed at 0.945083 during the user's ring expiry."""
    fixtures = Path(__file__).parent / 'fixtures' / 'tibia_stats'
    with Image.open(fixtures / 'empty_ring_before_offset.png') as reference, \
         Image.open(fixtures / 'empty_ring_one_pixel_offset.png') as capture:
        result = empty_slot_match(capture, reference)
    assert result.raw_score == pytest.approx(0.9450828594602079)
    assert result.offset == (0, 1)
    assert result.score >= EMPTY_THRESHOLD


def test_live_shifted_empty_slot_confirms_and_equips_without_recalibration():
    fixtures = Path(__file__).parent / 'fixtures' / 'tibia_stats'
    controls, trace = Mock(), Mock()
    with Image.open(fixtures / 'empty_ring_before_offset.png') as reference, \
         Image.open(fixtures / 'empty_ring_one_pixel_offset.png') as capture, \
         patch('src.auto_rings.load_empty_slot', return_value=reference), \
         patch('src.auto_rings.screen_reader.capture_region', return_value=capture):
        bot = RingBot(controls=controls, trace=trace)
        assert not bot.run_cycle('F10', (2396, 272, 26, 27), lambda: True, now=0)
        assert bot.run_cycle('F10', (2396, 272, 26, 27), lambda: True, now=1)
    controls.press.assert_called_once_with('f10')
    assert 'alignment=(0, 1)' in trace.call_args.args[0]


def test_live_occupied_ring_is_rejected_with_alignment_enabled():
    fixtures = Path(__file__).parent / 'fixtures' / 'tibia_stats'
    with Image.open(fixtures / 'empty_ring_before_offset.png') as reference, \
         Image.open(fixtures / 'occupied_ring_before_offset.png') as capture:
        assert empty_slot_score(capture, reference) < EMPTY_THRESHOLD


def test_alignment_does_not_discard_distinguishing_image_edges(empty_slot):
    # Cropping away the border would incorrectly make these two images equal.
    uniform = Image.new('RGB', empty_slot.size, (50, 55, 60))
    assert empty_slot_score(uniform, empty_slot) < EMPTY_THRESHOLD


def test_alignment_is_limited_to_one_screen_pixel():
    import numpy as np
    fixtures = Path(__file__).parent / 'fixtures' / 'tibia_stats'
    with Image.open(fixtures / 'empty_ring_before_offset.png') as reference:
        pixels = np.asarray(reference.convert('RGB'))
        shifted = np.pad(pixels, ((3, 0), (0, 0), (0, 0)), mode='edge')[:-3]
        assert empty_slot_score(Image.fromarray(shifted), reference) < EMPTY_THRESHOLD


def test_retina_alignment_uses_one_screen_pixel_from_calibration_metadata():
    import json
    from src.auto_rings import REGION_METADATA
    fixtures = Path(__file__).parent / 'fixtures' / 'tibia_stats'
    with Image.open(fixtures / 'empty_ring_before_offset.png') as reference, \
         Image.open(fixtures / 'empty_ring_one_pixel_offset.png') as capture:
        reference = reference.resize((52, 54), Image.Resampling.NEAREST)
        reference.info[REGION_METADATA] = json.dumps([2396, 272, 26, 27])
        capture = capture.resize((52, 54), Image.Resampling.NEAREST)
        result = empty_slot_match(capture, reference)
    assert result.offset == (0, 2)
    assert result.score >= EMPTY_THRESHOLD


def test_two_different_rejections_log_current_scores_instead_of_leaving_an_old_score(empty_slot):
    trace = Mock()
    first = Image.new('RGB', empty_slot.size, 'black')
    second = Image.new('RGB', empty_slot.size, (50, 55, 60))
    with patch('src.auto_rings.load_empty_slot', return_value=empty_slot), \
         patch('src.auto_rings.screen_reader.capture_region', side_effect=[first, second]):
        bot = RingBot(controls=Mock(), trace=trace)
        bot.run_cycle('F10', (1, 2, 32, 32), lambda: True, now=0)
        bot.run_cycle('F10', (1, 2, 32, 32), lambda: True, now=1)
    assert trace.call_count == 2
    assert bot.last_capture_at == 1
    assert f'match {bot.last_match.score:.3f}' in bot.status


def ring_on(empty_slot):
    image = empty_slot.copy()
    ImageDraw.Draw(image).ellipse((8, 8, 23, 23), outline=(220, 180, 40), width=3)
    return image


def test_removal_presses_only_after_two_frames_show_a_ring(empty_slot):
    bot = RingBot()
    with patch('src.auto_rings.load_empty_slot', return_value=empty_slot), \
         patch('src.auto_rings.screen_reader.capture_region', return_value=ring_on(empty_slot)), \
         patch('src.auto_rings.pyautogui.press') as press:
        assert not bot.remove_cycle('F10', (1, 2, 32, 32), lambda: True, now=0)
        assert bot.remove_cycle('F10', (1, 2, 32, 32), lambda: True, now=1)
    press.assert_called_once_with('f10')


def test_removal_never_presses_on_an_empty_slot(empty_slot):
    """The hotkey toggles: on an empty slot it would put a ring ON."""
    bot = RingBot()
    with patch('src.auto_rings.load_empty_slot', return_value=empty_slot), \
         patch('src.auto_rings.screen_reader.capture_region', return_value=empty_slot), \
         patch('src.auto_rings.pyautogui.press') as press:
        for now in range(10):
            assert not bot.remove_cycle('F10', (1, 2, 32, 32), lambda: True, now=now)
    press.assert_not_called()
    assert 'Ring off' in bot.status


def test_removal_gives_up_after_three_attempts(empty_slot):
    bot = RingBot()
    with patch('src.auto_rings.load_empty_slot', return_value=empty_slot), \
         patch('src.auto_rings.screen_reader.capture_region', return_value=ring_on(empty_slot)), \
         patch('src.auto_rings.pyautogui.press') as press:
        for now in range(60):
            bot.remove_cycle('F10', (1, 2, 32, 32), lambda: True, now=now)
    assert press.call_count == 3
    assert 'Could not take the ring off' in bot.status


def test_paused_rings_try_again_after_two_minutes(empty_slot):
    bot = RingBot()
    with patch('src.auto_rings.load_empty_slot', return_value=empty_slot), \
         patch('src.auto_rings.screen_reader.capture_region', return_value=empty_slot), \
         patch('src.auto_rings.pyautogui.press') as press:
        for now in range(0, 30):
            bot.run_cycle('f8', (1, 2, 32, 32), lambda: True, now=now)
        assert bot.paused and press.call_count == 3
        for now in range(30, 130):
            bot.run_cycle('f8', (1, 2, 32, 32), lambda: True, now=now)
        assert press.call_count == 3                      # still waiting
        for now in range(146, 150):
            bot.run_cycle('f8', (1, 2, 32, 32), lambda: True, now=now)
    assert press.call_count == 4                          # tried again by itself


def test_flickering_ring_sprite_is_not_logged_every_second(empty_slot):
    trace = Mock()
    frames = [ring_on(empty_slot), ring_on(empty_slot).rotate(1)] * 10
    with patch('src.auto_rings.load_empty_slot', return_value=empty_slot), \
         patch('src.auto_rings.screen_reader.capture_region', side_effect=frames):
        bot = RingBot(controls=Mock(), trace=trace)
        for now in range(20):
            bot.run_cycle('F10', (1, 2, 32, 32), lambda: True, now=now)
    assert trace.call_count <= 2


def test_out_of_rings_waits_longer_each_time_and_says_so_until_one_goes_on(empty_slot):
    """2026-12-15: out of rings, a try every 2 min pressed the hotkey 105 times in 80 min."""
    bot = RingBot()
    occupied = Image.new('RGB', (32, 32), 'red')
    frames = {'slot': empty_slot}
    with patch('src.auto_rings.load_empty_slot', return_value=empty_slot), \
         patch('src.auto_rings.screen_reader.capture_region', side_effect=lambda region: frames['slot']), \
         patch('src.auto_rings.pyautogui.press') as press:
        for now in range(0, 80 * 60):
            bot.run_cycle('f8', (1, 2, 32, 32), lambda: True, now=now)
            if now == 300:
                assert bot.failing and 'retrying in 5 min' in bot.status
        assert press.call_count == 3 * 8 and bot.failing     # rounds at 0, 2, 8, 18, 33, 48, 64, 79 min
        frames['slot'] = occupied
        bot.run_cycle('f8', (1, 2, 32, 32), lambda: True, now=80 * 60 + 900)
        bot.run_cycle('f8', (1, 2, 32, 32), lambda: True, now=80 * 60 + 901)
        assert not bot.failing

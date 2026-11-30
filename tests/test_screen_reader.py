"""Screen reader unit testing"""

import os

from unittest.mock import patch
from PIL import Image
import numpy as np
from src.screen_reader import (
    capture_region, binarize, split_digits, crop_box, save_template,
    load_templates, match_score, read_number, THRESHOLDS
)


def test_capture_region_keeps_full_resolution():
    """Saved window areas are moved to the window's screen position and keep Retina size"""

    def fake_run(args, check):
        Image.new("RGB", (40, 20)).save(args[-1])

    with patch("src.screen_reader.subprocess.run", side_effect=fake_run) as mock_run, \
         patch("src.window_capture.window_origin", return_value=(100, 30)), \
         patch("src.screen_reader.cached_game_window", return_value=None), \
         patch("src.screen_reader.capture_window_area", return_value=None):   # fallback path
        im = capture_region((5, 10, 20, 10))

        assert mock_run.call_args[0][0][:4] == ["screencapture", "-x", "-R", "105,40,20,10"]
        assert im.size == (40, 20)


def test_capture_region_uses_in_process_window_capture_first():
    from types import SimpleNamespace
    window_image = Image.new("RGB", (40, 20), (9, 9, 9))
    with patch("src.window_capture.window_origin", return_value=(100, 30)), \
         patch("src.screen_reader.cached_game_window", return_value=SimpleNamespace(window_id=600)), \
         patch("src.screen_reader.capture_window_area", return_value=window_image) as grab, \
         patch("src.screen_reader.subprocess.run") as slow:
        assert capture_region((5, 10, 20, 10)) is window_image
    grab.assert_called_once_with((105, 40, 20, 10), 600)
    slow.assert_not_called()


def test_split_digits_separates_and_drops_specks():
    """Tests digits split on empty columns and short specks are dropped"""
    mask = np.zeros((10, 12), dtype=bool)
    mask[1:9, 1:3] = True    # digit 1
    mask[1:9, 5:8] = True    # digit 2
    mask[8:9, 10:11] = True  # speck

    assert split_digits(mask) == [(1, 1, 3, 9), (5, 1, 8, 9)]


def test_binarize_uses_brightest_channel():
    """Tests bright pixels become text"""
    im = Image.new("RGB", (2, 1))
    im.putpixel((0, 0), (180, 180, 180))
    im.putpixel((1, 0), (73, 74, 74))

    assert binarize(im, 150).tolist() == [[True, False]]


FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def segment(name):
    """Binarizes and splits a soul fixture"""
    mask = binarize(Image.open(os.path.join(FIXTURES, name)), THRESHOLDS["soul"])
    return mask, split_digits(mask)


def test_read_number_from_other_capture(tmp_path, monkeypatch):
    """Tests digits taught from one capture read another capture"""
    monkeypatch.setattr("src.screen_reader.TEMPLATE_DIR", str(tmp_path))

    mask, boxes = segment("soul_105_a.png")

    for digit, box in zip("105", boxes):
        save_template("soul", digit, crop_box(mask, box))

    mask, boxes = segment("soul_105_b.png")

    value, _ = read_number(mask, boxes, load_templates("soul"))

    assert value == 105


def test_read_number_unknown_digit(tmp_path, monkeypatch):
    """Tests a digit that was never taught makes the read unknown"""
    monkeypatch.setattr("src.screen_reader.TEMPLATE_DIR", str(tmp_path))

    mask, boxes = segment("soul_105_a.png")

    save_template("soul", "1", crop_box(mask, boxes[0]))

    value, details = read_number(mask, boxes, load_templates("soul"))

    assert value is None
    assert "digit 2" in details


def test_save_template_skips_duplicates(tmp_path, monkeypatch):
    """Tests the same glyph is stored once"""
    monkeypatch.setattr("src.screen_reader.TEMPLATE_DIR", str(tmp_path))

    glyph = np.ones((4, 3), dtype=bool)

    assert save_template("soul", "1", glyph)
    assert save_template("soul", "1", glyph) is None
    assert len(load_templates("soul")["1"]) == 1


def test_match_score_rejects_different_size():
    """Tests glyphs of very different size never match"""
    assert match_score(np.ones((16, 4), dtype=bool), np.ones((16, 12), dtype=bool)) == 0.0


def segment_food(name):
    """Binarizes and splits a food fixture"""
    mask = binarize(Image.open(os.path.join(FIXTURES, name)), THRESHOLDS["food"])
    return mask, split_digits(mask)


def test_food_digits_keep_faint_four():
    """Tests the food 4 keeps its faint diagonal and 104 splits into 3 digits"""
    _, boxes = segment_food("food_104.png")

    assert [x1 - x0 for x0, _, x1, _ in boxes] == [5, 9, 8]


def test_food_digits_read_across_slots(tmp_path, monkeypatch):
    """Tests digits taught on one food slot read another slot"""
    monkeypatch.setattr("src.screen_reader.TEMPLATE_DIR", str(tmp_path))

    mask, boxes = segment_food("food_104.png")

    for digit, box in zip("104", boxes):
        save_template("food", digit, crop_box(mask, box))

    mask, boxes = segment_food("food_84.png")

    save_template("food", "8", crop_box(mask, boxes[0]))

    value, _ = read_number(mask, boxes, load_templates("food"))

    assert value == 84

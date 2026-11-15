"""Screen reader unit testing"""

from unittest.mock import patch
from PIL import Image
import numpy as np
from src.screen_reader import capture_region, binarize, split_digits


def test_capture_region_keeps_full_resolution():
    """Tests capture uses screencapture -R and keeps Retina size"""

    def fake_run(args, check):
        Image.new("RGB", (40, 20)).save(args[-1])

    with patch("src.screen_reader.subprocess.run", side_effect=fake_run) as mock_run:
        im = capture_region((5, 10, 20, 10))

        assert mock_run.call_args[0][0][:4] == ["screencapture", "-x", "-R", "5,10,20,10"]
        assert im.size == (40, 20)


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

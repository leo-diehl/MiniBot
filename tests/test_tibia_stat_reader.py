"""Train from actual UI stat crops, then read separately captured soul and mana."""

from pathlib import Path
from PIL import Image
import pytest
from src import screen_reader as reader
from src.auto_rings import EMPTY_THRESHOLD, empty_slot_score

FIXTURES = Path(__file__).parent / 'fixtures' / 'tibia_stats'


@pytest.fixture
def calibrated_stats(tmp_path, monkeypatch):
    from src import digit_reader
    monkeypatch.setattr(reader, 'TEMPLATE_DIR', str(tmp_path))
    # These tests cover the taught-digit reader: hide any learned model on disk.
    monkeypatch.setattr(digit_reader, 'MODEL_DIR', str(tmp_path / 'no_models'))
    for path in FIXTURES.glob('stats_*.png'):
        expected = path.stem.removeprefix('stats_')
        with Image.open(path) as image:
            mask = reader.binarize(image, 150)
        boxes = reader.split_number_digits(mask, 'soul')
        assert len(boxes) == len(expected)
        for font in ('soul', 'mana'):
            for digit, box in zip(expected, boxes):
                reader.save_template(font, digit, reader.crop_box(mask, box))
    assert set(reader.load_templates('soul')) == set('0123456789')


@pytest.mark.parametrize('font,value', [('soul',191),('soul',194),('soul',197),('soul',200),('mana',87),('mana',315),('mana',50),('mana',1470)])
def test_separately_captured_counter(calibrated_stats, font, value):
    with Image.open(FIXTURES / f'{font}_{value}_heldout.png') as image:
        actual, details, count = reader.read_image(image, font)
    assert actual == value, details
    assert count == len(str(value))


def test_stats_must_keep_one_pixel_gaps(calibrated_stats):
    with Image.open(FIXTURES / 'stats_87.png') as image:
        mask = reader.binarize(image, 150)
    assert len(reader.split_digits(mask)) == 1
    assert len(reader.split_number_digits(mask, 'mana')) == 2


def test_empty_ring_matches_separate_captures():
    reference = Image.open(FIXTURES / 'empty_ring_reference.png')
    for path in FIXTURES.glob('empty_ring_tibia_*.png'):
        with Image.open(path) as image:
            assert empty_slot_score(image, reference) >= EMPTY_THRESHOLD

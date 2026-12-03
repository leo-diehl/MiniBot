"""Learned digit reader: learn from one half of the samples, read the other half."""

import zlib
from pathlib import Path

import pytest
from PIL import Image

from src import digit_reader

SAMPLES = Path(__file__).parent / 'fixtures' / 'digits'


def samples():
    for path in sorted(SAMPLES.glob('*/*.png')):
        label = path.name.split('_')[0]
        yield path.parent.name, (None if label == 'empty' else label), path


def first_half(path):
    return zlib.crc32(path.name.encode()) % 2 == 0


@pytest.fixture(scope='module')
def models():
    training = []
    for font, label, path in samples():
        if label and first_half(path):
            with Image.open(path) as image:
                training.append((font, label, digit_reader.to_gray(image)))
    return digit_reader.learn_templates(training)


def read(models, font, path):
    with Image.open(path) as image:
        return digit_reader.read(image, font, models.get(digit_reader.MODEL_FONT[font], {}))


def test_unseen_samples_are_never_misread(models):
    """The bot may wait on an unknown number, but must never act on a wrong one."""
    wrong, correct, total = [], 0, 0
    for font, label, path in samples():
        if first_half(path):
            continue
        reading = read(models, font, path)
        expected = None if label is None else int(label)
        total += 1
        if reading.value == expected:
            correct += 1
        elif reading.value is not None:
            wrong.append((path.name, reading.value, reading.details))
    assert not wrong
    # Food has few samples per digit, so half of them often leaves it "unknown".
    assert correct / total > 0.6


@pytest.mark.parametrize('font', ['soul', 'mana'])
def test_stats_fonts_read_every_unseen_number(models, font):
    """Touching, anti-aliased digits (the old "106" failure) read correctly."""
    for _, label, path in (s for s in samples() if s[0] == font and s[1] and not first_half(s[2])):
        reading = read(models, font, path)
        assert reading.value == int(label), (path.name, reading.details)


def test_incomplete_model_refuses_to_read(models):
    without_eight = {d: v for d, v in models['food'].items() if d != '8'}
    path = next(p for f, label, p in samples() if f == 'food' and label and '0' in label)
    with Image.open(path) as image:
        reading = digit_reader.read(image, 'food', without_eight)
    assert reading.value is None
    assert 'not learned' in reading.details


def test_empty_area_reports_no_text(models):
    path = next(p for f, label, p in samples() if f == 'soul' and label is None)
    reading = read(models, 'soul', path)
    assert reading.value is None


def test_soul_numbers_never_seen_whole_still_read():
    """Live regression: soul 75/77/78/79 were refused, stalling rune making.

    Learned without those captures, they must still read: the reader has to
    combine digits it learned from other numbers, not recall whole numbers.
    """
    training, refused = [], []
    for font, label, path in samples():
        if '_refused_' in path.name:
            refused.append((font, label, path))
        elif label:
            with Image.open(path) as image:
                training.append((font, label, digit_reader.to_gray(image)))
    models = digit_reader.learn_templates(training)
    assert {label for _, label, _ in refused if label} == {'75', '77', '78', '79'}
    for font, label, path in refused:
        reading = read(models, font, path)
        assert reading.value == (int(label) if label else None), (path.name, reading.details)


def test_2x_capture_without_2x_model_is_shrunk_to_1x(tmp_path, monkeypatch, models):
    """A 2x (Retina) capture reads with the 1x model by shrinking it first."""
    from src import screen_reader
    monkeypatch.setattr(digit_reader, 'MODEL_DIR', str(tmp_path))
    digit_reader.save_models({'stats': models['stats']}, scale=1)
    path = next(p for f, label, p in samples() if f == 'mana' and label)
    with Image.open(path) as image:
        doubled = image.convert('RGB').resize((image.width * 2, image.height * 2), Image.Resampling.NEAREST)
    value, details, _ = screen_reader.read_image(doubled, 'mana', scale=2)
    assert value == int(path.name.split('_')[0]), details
    assert 'shrunk to 1x' in details


def test_lone_low_mana_digit_gets_no_phantom_neighbour(models, tmp_path, monkeypatch):
    """Live: at low mana a single digit sits beside textured background, which
    was matched as a phantom "5" ("2" read as "25", refused only by luck)."""
    from src import screen_reader
    monkeypatch.setattr(digit_reader, 'MODEL_DIR', str(tmp_path))
    digit_reader.save_models({'stats': models['stats']}, scale=1)
    captures = sorted((Path(__file__).parent / 'fixtures' / 'digits_2x' / 'mana').glob('*.png'))
    assert len(captures) == 6
    for path in captures:
        with Image.open(path) as image:
            value, details, _ = screen_reader.read_image(image, 'mana', scale=2)
        assert value == int(path.name.split('_')[0]), (path.name, details)


def test_can_read_counts_learned_models_not_only_taught_digits(tmp_path, monkeypatch, models):
    """Start used to demand taught digits even when a learned model would read the number."""
    from src import screen_reader
    monkeypatch.setattr(digit_reader, 'MODEL_DIR', str(tmp_path))
    monkeypatch.setattr(screen_reader, 'TEMPLATE_DIR', str(tmp_path / 'taught'))
    assert not screen_reader.can_read('mana', 2)
    digit_reader.save_models({'stats': models['stats']}, scale=2)
    assert screen_reader.can_read('mana', 2) and screen_reader.can_read('soul', 2)
    assert not screen_reader.can_read('mana', 1)   # a 2x model cannot read 1x captures
    digit_reader.save_models({'stats': models['stats']}, scale=1)
    assert screen_reader.can_read('mana', 3)       # other scales shrink to the 1x model

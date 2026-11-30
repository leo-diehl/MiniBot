"""Score a digit reader against labelled samples.

    .venv/bin/python -m tools.eval_digits [reader] [--scale 2]

Samples: debug/digit_samples/<scale>/<font>/<value>_*.png plus the test fixtures (1x).
Outcomes per sample:
  correct  - read the labelled value
  unknown  - declined to answer (safe: the bot just waits)
  WRONG    - answered with a different value (dangerous: the bot acts on it)
"""

import glob
import os
import sys
from collections import Counter

from PIL import Image

from src import screen_reader

FIXTURES = os.path.join(os.path.dirname(__file__), "..", "tests", "fixtures", "tibia_stats")


SCALE = 1   # which screen scale's samples to use; set by --scale


def samples_folder(scale=None):
    from src.digit_reader import scale_name
    return os.path.join(screen_reader.DEBUG_DIR, "digit_samples", scale_name(scale or SCALE))


def parse_scale(argv):
    """Read and remove "--scale N" from argv (default 1)."""
    global SCALE
    if "--scale" in argv:
        i = argv.index("--scale")
        SCALE = float(argv[i + 1])
        del argv[i:i + 2]
    return SCALE


def labelled_samples():
    """Yield (font, expected value, path). Test fixtures are 1x captures."""
    for font in ("soul", "mana", "food"):
        for path in sorted(glob.glob(os.path.join(samples_folder(), font, "*.png"))):
            label = os.path.basename(path).split("_")[0]
            if label.isdigit():
                yield font, int(label), path
            elif label == "empty":   # no number shown: the right answer is "nothing"
                yield font, None, path
        for path in sorted(glob.glob(os.path.join(FIXTURES, f"{font}_*_heldout.png")) if SCALE == 1 else []):
            yield font, int(os.path.basename(path).split("_")[1]), path


def current_reader(image, font):
    value, details, _ = screen_reader.read_image(image, font, scale=SCALE)
    return value, details


def in_training_half(path):
    """Split by the NUMBER shown, not by file.

    The collector saves the same number many times with near-identical pixels.
    Splitting by file put copies of "136" on both sides, so the test measured
    recall of seen numbers. Splitting by number tests numbers never seen as a
    whole, which is what the bot meets live. Fixtures are never learned from.
    """
    import zlib
    if "fixtures" in path:
        return False
    font = os.path.basename(os.path.dirname(path))
    label = os.path.basename(path).split("_")[0]
    return zlib.crc32(f"{font}/{label}".encode()) % 2 == 0


def learned_reader_factory(flip=False):
    """Learn templates from one half of the samples, score on the other half and the fixtures."""
    from src import digit_reader
    samples = list(labelled_samples())
    train = []
    for font, expected, path in samples:
        if in_training_half(path) != flip and expected is not None and "fixtures" not in path:
            with Image.open(path) as image:
                train.append((font, str(expected), digit_reader.to_gray(image)))
    models = digit_reader.learn_templates(train)
    for font, digits in sorted(models.items()):
        print(f"learned {font}: " + " ".join(f"{d}x{len(v)}" for d, v in sorted(digits.items())))
    held_out = {path for _, _, path in samples if in_training_half(path) == flip or "fixtures" in path}

    def reader(image, font, path=None):
        reading = digit_reader.read(image, font, models.get(digit_reader.MODEL_FONT[font], {}))
        return reading.value, reading.details

    return reader, held_out


READERS = {"current": current_reader, "learned": learned_reader_factory}


def evaluate(reader, verbose=True, only=None):
    results = Counter()
    for font, expected, path in labelled_samples():
        if only is not None and path not in only:
            continue
        with Image.open(path) as image:
            value, details = reader(image.convert("RGB"), font)
        if expected is None:
            outcome = "correct" if value is None else "WRONG"
        else:
            outcome = "correct" if value == expected else ("unknown" if value is None else "WRONG")
        results[font, outcome] += 1
        if verbose and outcome != "correct":
            print(f"  {outcome:7} {font} expected {expected!s:>5} got {value!s:>5}  {os.path.basename(path)}  ({details})")
    for font in ("soul", "mana", "food"):
        total = sum(results[font, o] for o in ("correct", "unknown", "WRONG"))
        if total:
            print(f"{font}: {results[font, 'correct']}/{total} correct, "
                  f"{results[font, 'unknown']} unknown, {results[font, 'WRONG']} WRONG")
    return results


if __name__ == "__main__":
    parse_scale(sys.argv)
    name = sys.argv[1] if len(sys.argv) > 1 else "current"
    print(f"Reader: {name}")
    if name == "current":
        evaluate(current_reader)
    else:
        total = Counter()
        for flip in (False, True):
            reader, held_out = learned_reader_factory(flip)
            print(f"--- fold {int(flip) + 1}: scoring on {len(held_out)} unseen samples")
            total += evaluate(reader, only=held_out)
        print("=== both folds")
        for font in ("soul", "mana", "food"):
            n = sum(total[font, o] for o in ("correct", "unknown", "WRONG"))
            print(f"{font}: {total[font, 'correct']}/{n} correct, {total[font, 'unknown']} unknown, "
                  f"{total[font, 'WRONG']} WRONG")

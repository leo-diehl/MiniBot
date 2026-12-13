"""
Screen reader module

Captures small screen regions at full (Retina) resolution
so pixel fonts stay sharp for digit reading.
"""

import os
import subprocess
import tempfile
from datetime import datetime
import numpy as np
from PIL import Image

from src.window_capture import cached_game_window, capture_window_area, to_screen

BASE_DIR = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

DEBUG_DIR = os.path.join(BASE_DIR, "debug")

# Brightness cut-off per font: soul text sits on a flat dark background.
# The food count font is tiny and blurry: strokes reach ~190-218 while the
# holes of 0/4/8 reach ~170, so it needs a higher cut-off to keep them open.
THRESHOLDS = {
    "soul": 150,
    "mana": 150,
    "capacity": 150,
    "food": 175
}


def capture_region(region):
    """
    Captures a saved area (left, top, width, height) in window points.
    Every capture of a saved area goes through here, so this is the one
    place where window points become screen points.
    Returns the full resolution image (2x size on Retina).
    """

    screen = to_screen(region)
    try:
        image = capture_window_area(screen, cached_game_window().window_id)
    except Exception:
        image = None
    # Same pixels as screencapture (checked: zero difference), ~150x faster.
    return image if image is not None else capture_screen_region(screen)


def capture_screen_region(region):
    """Captures (left, top, width, height) in screen points."""

    left, top, width, height = region

    fh, filepath = tempfile.mkstemp(".png")
    os.close(fh)

    try:
        subprocess.run(
            ["screencapture", "-x", "-R", f"{left},{top},{width},{height}", filepath],
            check=True
        )

        with Image.open(filepath) as im:
            im.load()
            return im.copy()

    finally:
        os.unlink(filepath)


def save_debug_capture(name, region):
    """
    Saves a capture of region to debug/<name>_<time>.png.
    Returns (path, image).
    """

    os.makedirs(DEBUG_DIR, exist_ok=True)

    im = capture_region(region)

    path = os.path.join(
        DEBUG_DIR,
        f"{name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    )

    im.save(path)

    return path, im


def save_debug_image(name, image):
    """Save an already captured image to debug/<name>_<time>.png; returns the path."""
    os.makedirs(DEBUG_DIR, exist_ok=True)
    path = os.path.join(DEBUG_DIR, f"{name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
    image.save(path)
    return path


def binarize(im, threshold=150):
    """
    Returns a boolean mask of bright (text) pixels.
    Uses the brightest channel so grey and white text both count.
    """

    pixels = np.array(im.convert("RGB"))

    return pixels.max(axis=2) > threshold


def split_digits(mask, min_height_ratio=0.6, max_inner_gap=1):
    """
    Splits a text mask into digit boxes (x0, y0, x1, y1), left to right.
    Digits are separated by empty columns. Gaps of up to max_inner_gap
    columns are bridged, since faint strokes (the diagonal of the food 4)
    can break off; real digits sit further apart. Boxes much shorter than
    the tallest one (icon specks, cut edges) are dropped.
    """

    columns = mask.any(axis=0).copy()

    # Bridge narrow gaps between filled columns
    filled = np.where(columns)[0]

    for a, b in zip(filled, filled[1:]):
        if 1 < b - a <= max_inner_gap + 1:
            columns[a:b] = True

    boxes = []
    x = 0

    while x < len(columns):

        if not columns[x]:
            x += 1
            continue

        x0 = x

        while x < len(columns) and columns[x]:
            x += 1

        rows = np.where(mask[:, x0:x].any(axis=1))[0]

        boxes.append((x0, int(rows[0]), x, int(rows[-1]) + 1))

    if not boxes:
        return []

    tallest = max(y1 - y0 for _, y0, _, y1 in boxes)

    return [
        box for box in boxes
        if box[3] - box[1] >= tallest * min_height_ratio
    ]


def split_number_digits(mask, font):
    """Stats use one-pixel digit gaps; only the blurry food font needs bridging."""
    return split_digits(mask, max_inner_gap=1 if font == "food" else 0)


def save_debug_mask(path, mask, boxes, zoom=8):
    """
    Saves an enlarged black/white image of what the reader sees,
    with a red frame around each digit box.
    """

    rgb = np.where(mask[..., None], 255, 0).astype(np.uint8).repeat(3, axis=2)

    for x0, y0, x1, y1 in boxes:
        rgb[y0:y1, [x0, x1 - 1]] = (255, 0, 0)
        rgb[[y0, y1 - 1], x0:x1] = (255, 0, 0)

    im = Image.fromarray(rgb)

    im.resize((im.width * zoom, im.height * zoom), Image.NEAREST).save(path)


TEMPLATE_DIR = os.path.join(BASE_DIR, "digit_templates")


def crop_box(mask, box):
    """Returns the mask inside a digit box"""

    x0, y0, x1, y1 = box

    return mask[y0:y1, x0:x1]


def save_template(font, digit, glyph):
    """
    Saves a digit glyph as digit_templates/<font>/<digit>_<n>.png.
    Several variants per digit are kept (icon backgrounds differ).
    """

    folder = os.path.join(TEMPLATE_DIR, font)

    os.makedirs(folder, exist_ok=True)

    for existing in load_templates(font).get(digit, []):
        if existing.shape == glyph.shape and (existing == glyph).all():
            return None

    n = 0

    while os.path.exists(os.path.join(folder, f"{digit}_{n}.png")):
        n += 1

    path = os.path.join(folder, f"{digit}_{n}.png")

    Image.fromarray(np.where(glyph, 255, 0).astype(np.uint8)).save(path)

    return path


def load_templates(font):
    """
    Returns {digit: [glyph masks]} for a font.
    """

    folder = os.path.join(TEMPLATE_DIR, font)

    templates = {}

    if not os.path.isdir(folder):
        return templates

    for name in sorted(os.listdir(folder)):

        if not name.endswith(".png"):
            continue

        digit = name.split("_")[0]

        glyph = np.array(Image.open(os.path.join(folder, name)).convert("L")) > 127

        templates.setdefault(digit, []).append(glyph)

    return templates


def match_score(glyph, template, size_tolerance=2):
    """
    Returns the share of matching pixels (0-1).
    Glyphs whose size differs too much from the template score 0.
    """

    gh, gw = glyph.shape
    th, tw = template.shape

    if abs(gh - th) > size_tolerance or abs(gw - tw) > size_tolerance:
        return 0.0

    if glyph.shape != template.shape:
        glyph = np.array(
            Image.fromarray(glyph).resize((tw, th), Image.NEAREST)
        )

    return float((glyph == template).mean())


def match_digit(glyph, templates):
    """
    Returns (digit, score) of the best matching template.
    """

    best = (None, 0.0)

    for digit, variants in templates.items():
        for template in variants:
            score = match_score(glyph, template)

            if score > best[1]:
                best = (digit, score)

    return best


def read_number(mask, boxes, templates, min_score=0.85):
    """
    Reads digit boxes into an int.
    Returns (value, details); value is None when any digit is
    missing or below min_score, so callers never act on a guess.
    """

    if not boxes:
        return None, "no digits found"

    if not templates:
        return None, "no digits taught yet"

    digits = []

    for i, box in enumerate(boxes):

        digit, score = match_digit(crop_box(mask, box), templates)

        if digit is None or score < min_score:
            return None, f"digit {i + 1} not recognised (best {digit} at {score:.2f})"

        digits.append((digit, score))

    value = int("".join(d for d, _ in digits))

    worst = min(score for _, score in digits)

    return value, f"lowest digit match {worst:.2f}"


last_captures = {}


def read_region(region, font):
    """
    Captures and reads the number in a region.
    Returns (value, details, digit_count); value is None when unsure.
    """

    image = capture_region(region)
    last_captures[font] = image   # kept for diagnostics when a reading fails
    return read_image(image, font, scale=image_scale(image, region))


def image_scale(image, region):
    """Pixels per point of a capture of `region` (1 on a normal screen, 2 on Retina)."""
    return round(image.width / region[2]) if region and region[2] else 1


def read_image(image, font, scale=1):
    """Read a number with the learned model for this screen scale, or the taught
    digits (1x only) if none is trained.

    Returns (value, details, digit_count); value is None when unsure.
    digit_count is 0 only when the area shows no text at all.
    """
    from src import digit_reader   # imported here: digit_reader imports this module

    models = digit_reader.load_models(font, scale)
    if not models and scale != 1:
        # Nothing learned for this scale: shrink to 1x and read that. Tested on
        # the 2x MacBook screen: soul and mana read like their 1x captures, as
        # long as the capture starts on a whole point (saved areas always do).
        if not can_read(font, 1):
            return None, f"no digits for {digit_reader.scale_name(scale)} or 1x screens yet", 1
        value, details, count = read_image(to_single_scale(image, scale), font, scale=1)
        return value, f"{details}; {digit_reader.scale_name(scale)} shrunk to 1x", count
    if models:
        reading = digit_reader.read(image, font, models)
        count = len(reading.digits) or (1 if reading.has_text else 0)
        return reading.value, reading.details, count

    return read_image_taught(image, font)


def to_single_scale(image, scale):
    """The capture with one pixel per point."""
    if scale == 1:
        return image
    return image.resize((max(1, round(image.width / scale)), max(1, round(image.height / scale))),
                        Image.Resampling.BOX)


def has_model(font, scale=1):
    """Digits learned from many samples, for this scale or for 1x: nothing has to be taught."""
    from src import digit_reader
    return bool(digit_reader.load_models(font, scale) or (scale != 1 and digit_reader.load_models(font, 1)))


def can_read(font, scale=1):
    """True when read_image has something to read this font with at this scale:
    a learned model, or taught digits (captures of other scales are shrunk to 1x)."""
    return has_model(font, scale) or bool(load_templates(font))


def read_image_taught(image, font):
    """Older reader: binarize, split at empty columns, match taught digits."""
    mask = binarize(image, THRESHOLDS[font])

    boxes = split_number_digits(mask, font)

    value, details = read_number(mask, boxes, load_templates(font), min_score=0.93 if font in ("soul", "mana") else 0.85)

    return value, details, len(boxes)

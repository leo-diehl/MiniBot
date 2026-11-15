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

BASE_DIR = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

DEBUG_DIR = os.path.join(BASE_DIR, "debug")

# Brightness cut-off per region: soul text sits on a flat dark background,
# the food count is drawn over the item icon, which has brighter pixels.
THRESHOLDS = {
    "soul_region": 150,
    "food_region": 160
}


def capture_region(region):
    """
    Captures region (left, top, width, height) in screen points.
    Returns the full resolution image (2x size on Retina).
    """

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


def binarize(im, threshold=150):
    """
    Returns a boolean mask of bright (text) pixels.
    Uses the brightest channel so grey and white text both count.
    """

    pixels = np.array(im.convert("RGB"))

    return pixels.max(axis=2) > threshold


def split_digits(mask, min_height_ratio=0.6):
    """
    Splits a text mask into digit boxes (x0, y0, x1, y1), left to right.
    Digits are separated by empty columns. Boxes much shorter than the
    tallest one (icon specks, cut edges) are dropped.
    """

    columns = mask.any(axis=0)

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

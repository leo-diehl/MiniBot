"""Draw labelled samples on contact sheets for checking by eye.

    .venv/bin/python -m tools.review_labels [font] [--scale 2]

Writes debug/digit_samples/review_<font>_<n>.png: each sample enlarged with
its number in the sheet and its current label. Fix a label by renaming the
file: the label is the part of the name before the first "_".
"""

import glob
import os
import sys

from PIL import Image, ImageDraw

from src.screen_reader import DEBUG_DIR

SAMPLES = os.path.join(DEBUG_DIR, "digit_samples")
ZOOM, COLUMNS, PER_SHEET = 8, 8, 48


def sheets(font):
    paths = sorted(glob.glob(os.path.join(SAMPLES, font, "*.png")))
    written = []
    for page, first in enumerate(range(0, len(paths), PER_SHEET), 1):
        batch = paths[first:first + PER_SHEET]
        images = [Image.open(p).convert("RGB") for p in batch]
        cell_w = max(i.width for i in images) * ZOOM + 16
        cell_h = max(i.height for i in images) * ZOOM + 26
        rows = (len(images) + COLUMNS - 1) // COLUMNS
        sheet = Image.new("RGB", (cell_w * COLUMNS, cell_h * rows), "white")
        draw = ImageDraw.Draw(sheet)
        for n, (path, image) in enumerate(zip(batch, images)):
            x, y = (n % COLUMNS) * cell_w, (n // COLUMNS) * cell_h
            label = os.path.basename(path).split("_")[0]
            draw.text((x + 6, y + 4), f"#{first + n}  {label}", fill="red")
            sheet.paste(image.resize((image.width * ZOOM, image.height * ZOOM), Image.Resampling.NEAREST),
                        (x + 6, y + 20))
        out = os.path.join(SAMPLES, f"review_{font}_{page}.png")
        sheet.save(out)
        written.append(out)
    return paths, written


if __name__ == "__main__":
    from tools import eval_digits
    eval_digits.parse_scale(sys.argv)
    SAMPLES = eval_digits.samples_folder()
    for font in sys.argv[1:] or ["soul", "mana", "food"]:
        paths, written = sheets(font)
        print(f"{font}: {len(paths)} samples -> {', '.join(written)}")

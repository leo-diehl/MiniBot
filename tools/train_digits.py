"""Learn digit models from all checked samples and save them for the bot.

    .venv/bin/python -m tools.train_digits [--scale 2]

Reads debug/digit_samples/<scale>/<font>/<label>_*.png (and the 1x test
fixtures), writes digit_models/<scale>/<model font>/<digit>_<n>.npy. A font is only saved when
all ten digits were learned; the bot refuses incomplete models anyway.
"""

import os
import shutil
import sys

from PIL import Image

from src import digit_reader
from tools import eval_digits
from tools.eval_digits import labelled_samples


def main():
    scale = eval_digits.parse_scale(sys.argv)
    samples = []
    for font, expected, path in labelled_samples():
        if expected is not None:
            with Image.open(path) as image:
                samples.append((font, str(expected), digit_reader.to_gray(image)))
    models = digit_reader.learn_templates(samples)
    for model, digits in sorted(models.items()):
        missing = sorted(set("0123456789") - set(digits))
        summary = " ".join(f"{d}x{len(v)}" for d, v in sorted(digits.items()))
        if missing:
            print(f"{model}: NOT saved, missing digits {' '.join(missing)} ({summary})")
            continue
        folder = os.path.join(digit_reader.model_folder(scale), model)
        shutil.rmtree(folder, ignore_errors=True)   # replace, don't mix with an older model
        digit_reader.save_models({model: digits}, scale)
        print(f"{model}: saved {summary} -> {folder}")


if __name__ == "__main__":
    main()

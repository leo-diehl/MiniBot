"""Collect labelled soul/mana captures while you play.

    .venv/bin/python -m tools.collect_digits [minutes]

Captures the saved soul, mana and food count areas, plus extra areas from
tools.pick_sample_areas, every 2 seconds, skips images it has
already saved, labels new ones with macOS text recognition and writes
debug/digit_samples/<scale>/<font>/<label>_<time>.png ("unlabelled" when Vision
reads nothing). Labels are a first guess: review them before trusting them.
"""

import hashlib
import os
import sys
import time
from datetime import datetime

from src import screen_reader
from src.managers import config_manager as config
from src.digit_reader import scale_name
from tools.pick_sample_areas import load_areas
from tools.vision_ocr import recognize_number

OUT = os.path.join(screen_reader.DEBUG_DIR, "digit_samples")
AREAS = {"soul": "soul_region", "mana": "mana_region"}


def main(minutes=10.0, interval=2.0):
    regions = {}   # name -> (font, region in window points)
    for font, key in AREAS.items():
        if config.load_region(key):
            regions[font] = (font, config.load_region(key))
    for i, food in enumerate(config.load_value("foods") or []):
        if food.get("region"):
            regions[f"food {food['key'] or i + 1}"] = ("food", tuple(food["region"]))
    expect_empty = set()
    for i, extra in enumerate(load_areas()):
        name = f"{extra['font']} extra {i + 1}"
        regions[name] = (extra["font"], tuple(extra["region"]))
        if extra.get("expect") == "empty":
            expect_empty.add(name)
    if not regions:
        raise SystemExit("No number areas saved yet")
    seen = set()
    from PIL import Image
    for folder, _, names in os.walk(OUT):
        for name in names:
            if name.endswith(".png") and not name.startswith("review_"):
                with Image.open(os.path.join(folder, name)) as saved_image:
                    seen.add(hashlib.sha1(saved_image.convert("RGB").tobytes()).hexdigest())

    end = time.monotonic() + minutes * 60
    saved = 0
    print(f"Collecting {len(regions)} areas ({', '.join(regions)}) for {minutes:g} min. Keep Tibia visible; Ctrl+C stops.")
    while time.monotonic() < end:
        for name, (font, region) in regions.items():
            try:
                image = screen_reader.capture_region(region)
            except Exception as exc:
                print(f"{name}: capture failed: {exc}")
                continue
            # Identical pixels give identical bytes, so a hash finds repeats.
            digest = hashlib.sha1(image.convert("RGB").tobytes()).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            label = recognize_number(image) or ("empty" if name in expect_empty else "unlabelled")
            # 1x and 2x (Retina) captures of the same digit are different images: keep them apart.
            folder = os.path.join(OUT, scale_name(screen_reader.image_scale(image, region)), font)
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, f"{label}_{datetime.now():%H%M%S_%f}.png")
            image.save(path)
            saved += 1
            print(f"{name}: {label}  ({saved} new)")
        time.sleep(interval)
    print(f"Done: {saved} new samples in {OUT}")


if __name__ == "__main__":
    try:
        main(float(sys.argv[1]) if len(sys.argv) > 1 else 10.0)
    except KeyboardInterrupt:
        print("Stopped")

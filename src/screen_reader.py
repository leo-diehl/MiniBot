"""
Screen reader module

Captures small screen regions at full (Retina) resolution
so pixel fonts stay sharp for digit reading.
"""

import os
import subprocess
import tempfile
from datetime import datetime
from PIL import Image

BASE_DIR = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

DEBUG_DIR = os.path.join(BASE_DIR, "debug")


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

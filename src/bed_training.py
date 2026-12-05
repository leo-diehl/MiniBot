"""Log out into offline training: right-click the bed, then Train on the Magic row.

Seen live on 2026-12-05 (Tibia for macOS, house bed):
- right-click uses an object directly (no context menu). A bed is used from
  its head end (the pillow); the foot end answers "You cannot use this object";
- using it opens the "Offline Training" dialog near the bed: one row per skill
  (Magic first), each with a Train button, and Cancel. Escape closes it;
- Train logs out, so the window title goes from "Tibia - <name>" to "Tibia".

The dialog is found by its title: the bright letters of "Offline Training"
(src/data/offline_training_title.png, captured at 2x), matched on a
black-and-white version of the window so the stone texture does not count
(1.0 on the dialog, 0.55 elsewhere). The Magic Train button is at a fixed
offset from the title.
"""

import os
import time

import cv2
import numpy as np
from PIL import Image

TITLE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "offline_training_title.png")
TITLE_SCALE = 2            # the title image was captured on a 2x screen
TEXT_CUTOFF = 130          # the letters are brighter than this, the stone background is not
MATCH_THRESHOLD = 0.85
MAGIC_TRAIN_OFFSET = (133.5, 102.5)   # points from the title image's top-left to the Magic Train button
DIALOG_WAIT = 6.0         # Tibia walks to the bed first when it is not next to it
LOGOUT_WAIT = 10.0


def _letters(gray):
    return ((gray > TEXT_CUTOFF) * 255).astype(np.uint8)


def find_dialog(image, scale, title=None):
    """(score, top-left of the title in window points) of the Offline Training dialog."""
    if title is None:
        title = Image.open(TITLE_PATH)
    title = title.convert("L")
    if scale != TITLE_SCALE:
        size = (max(1, round(title.width * scale / TITLE_SCALE)), max(1, round(title.height * scale / TITLE_SCALE)))
        title = title.resize(size, Image.Resampling.BILINEAR)
    found = cv2.matchTemplate(_letters(np.asarray(image.convert("L"))), _letters(np.asarray(title)),
                              cv2.TM_CCOEFF_NORMED)
    _, score, _, (x, y) = cv2.minMaxLoc(found)
    return float(score), (x / scale, y / scale)


def train_in_bed(bed, log, click, press, capture, game_state, sleep=time.sleep, clock=time.monotonic):
    """Right-click the bed at `bed` (window points), Train Magic, confirm the logout.

    click(x, y, button) takes window points; capture() returns (image, scale).
    Returns True once Tibia shows it left the game, else False (dialog closed).
    """
    click(bed[0], bed[1], 'right')
    deadline, found = clock() + DIALOG_WAIT, None
    while clock() < deadline:
        sleep(0.4)
        image, scale = capture()
        score, at = find_dialog(image, scale)
        if score >= MATCH_THRESHOLD:
            found = at
            break
    if found is None:
        log('Bed: no Offline Training dialog after using the bed')
        press('escape')
        return False
    click(found[0] + MAGIC_TRAIN_OFFSET[0], found[1] + MAGIC_TRAIN_OFFSET[1], 'left')
    deadline = clock() + LOGOUT_WAIT
    while clock() < deadline:
        sleep(0.5)
        state = game_state()
        if state is not None and not state['in_game']:
            log('Bed: offline training (Magic) started, logged out')
            return True
    log('Bed: still in game after pressing Train')
    press('escape')
    return False

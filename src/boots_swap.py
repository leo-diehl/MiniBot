"""Put on soft boots (a spare pair when they wear out, or after a rest), or notice that none is left.

Seen live on 2026-12-07 (Tibia for macOS):
- dragging a charged pair from an open backpack onto the boots slot swaps it
  with the worn-out pair in one move;
- from a trunk the game refuses that swap ("There is not enough room."), so
  only a pair you carry counts as a spare;
- an "Equip soft boots" action button counts the charged pairs you carry, worn
  or packed, and never a worn-out one. At 0 it is greyed out. A pair in a
  trunk does not count;
- that button took a charged pair off but did not put one on, with the slot
  empty or holding the worn-out pair. So the swap is a drag, not a hotkey;
- dropping the boots on the backpack slot takes them off into the main backpack.

Everything is found by picture, in an image with one pixel per window point:
- src/data/soft_boots_spare.png: a charged pair in a container slot, frame
  included. 1.0 on a spare, 0.87 on a worn-out pair, 0.56 or less on anything
  else. The action button does not match (dragging it would unassign it);
- src/data/soft_boots_none_*.png: two animation frames of the greyed-out
  button, without its hotkey label. 0.81 to 1.0 when greyed, 0.67 or less lit;
- src/data/empty_boots_slot.png: the middle of the empty slot. 1.0 when empty,
  0.42 or less with any boots in it.
"""

import os

import cv2
import numpy as np
from PIL import Image

from src.attempts import Attempts

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
SPARE_THRESHOLD = 0.95
NONE_THRESHOLD = 0.75
EMPTY_THRESHOLD = 0.9
LOOK_SECONDS = 5
CONFIRMATIONS = 2          # looks in a row with the greyed-out button
HIDDEN_SECONDS = 60        # no spare in sight and no greyed-out button: give up after this long
MAX_ATTEMPTS = 3
RECHECK_SECONDS = 3        # the slot needs a moment after a swap


def _load(name):
    with Image.open(os.path.join(DATA, name)) as image:
        return np.asarray(image.convert('RGB'))


def in_points(image, scale):
    """The window capture with one pixel per point, whatever the screen."""
    image = image.convert('RGB')
    if scale != 1:
        image = image.resize((round(image.width / scale), round(image.height / scale)), Image.Resampling.BOX)
    return np.asarray(image)


def _best(pixels, template):
    _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(pixels, template, cv2.TM_CCOEFF_NORMED))
    return float(score), (x + template.shape[1] / 2, y + template.shape[0] / 2)


def find_spare(pixels):
    """Centre of the first charged pair in an open container, in window points, or None.

    Boots that were taken off go to the front of the backpack. Taking the first
    pair uses one up before the next is started.
    """
    template = _load('soft_boots_spare.png')
    scores = cv2.matchTemplate(pixels, template, cv2.TM_CCOEFF_NORMED)
    rows, columns = np.nonzero(scores >= SPARE_THRESHOLD)
    if not len(rows):
        return None
    height, width = template.shape[:2]
    first_row = rows < rows[0] + height / 2          # a match can be a pixel higher in the next slot
    left = columns[first_row].min()
    _, _, _, (x, y) = cv2.minMaxLoc(scores[rows[0]:rows[0] + height // 2, left:left + width // 2])
    return float(left + x + width / 2), float(rows[0] + y + height / 2)


def none_left(pixels):
    """True when the soft boots action button is greyed out."""
    return any(_best(pixels, _load(f'soft_boots_none_{frame}.png'))[0] >= NONE_THRESHOLD for frame in (1, 2))


def slot_empty(image, region):
    """Is the boots slot empty? `image` is a capture of `region`, at any scale."""
    pixels, template = in_points(image, image.width / region[2]), _load('empty_boots_slot.png')
    if pixels.shape[0] < template.shape[0] or pixels.shape[1] < template.shape[1]:
        return False
    return _best(pixels, template)[0] >= EMPTY_THRESHOLD


def capture_game():
    """The Tibia window as an image with one pixel per point."""
    from src.window_capture import capture_window_area, find_game_window
    window = find_game_window()
    image = window and capture_window_area((window.left, window.top, window.width, window.height), window.window_id)
    if image is None:
        raise RuntimeError('Could not capture the Tibia window')
    return in_points(image, image.width / window.width)


class BootsSwap:
    """look() while a pair is needed, then swap() when `ready`. `out` once no pair can be put on."""

    def __init__(self, capture=capture_game):
        self.capture = capture
        self.reset()

    def reset(self):
        self.ready = False       # a spare you carry was in sight at the last look
        self.out = False
        self.reason = ''         # why `out`
        self.status = ''
        self.tries = Attempts(MAX_ATTEMPTS)
        self.next_look = 0
        self.empty_looks = 0
        self.hidden_since = None

    def _give_up(self, reason):
        self.ready, self.out, self.reason = False, True, reason
        self.status = reason

    def look(self, now):
        """Is there a spare? Sends no input."""
        if self.out or now < self.next_look:
            return
        self.next_look = now + LOOK_SECONDS
        if self.hidden_since is None:
            self.hidden_since = now
        self.ready = False
        try:
            pixels = self.capture()
        except Exception:
            if now - self.hidden_since >= HIDDEN_SECONDS:
                self._give_up('the Tibia window could not be searched for a spare')
                return
            raise
        in_sight = find_spare(pixels) is not None
        # Greyed out: no charged pair on you, so one in sight is in a trunk and cannot be swapped.
        greyed = none_left(pixels)
        self.ready = in_sight and not greyed
        if self.ready:
            self.empty_looks, self.hidden_since = 0, None
            if self.tries.used_up(now):
                self._give_up(f'the pair did not go on in {MAX_ATTEMPTS} tries')
            else:
                self.status = 'putting on a pair from the backpack'
            return
        self.empty_looks = self.empty_looks + 1 if greyed else 0
        if self.empty_looks >= CONFIRMATIONS:
            self._give_up('the only charged pair is not in your backpack' if in_sight else 'no charged pair left')
        elif now - self.hidden_since >= HIDDEN_SECONDS:
            self._give_up('no charged pair in an open backpack')
        elif greyed:
            self.status = 'no charged pair on you, confirming'
        else:
            self.status = 'no charged pair in sight; open the backpack that has one'

    def swap(self, slot, drag, now):
        """Drag a spare onto the slot centre. Returns whether it was dragged."""
        self.ready = False
        # Look again: a new rune or a looted item shifts everything in the backpack.
        spare = find_spare(self.capture())
        if spare is None:
            return False
        self.tries.sent(now)
        self.next_look = now + RECHECK_SECONDS
        drag(spare, slot)
        return True

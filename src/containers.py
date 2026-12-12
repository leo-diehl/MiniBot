"""Open containers in the Tibia window: where they are, what each slot holds, and how many.

Works on an image with one pixel per window point (boots_swap.in_points), so it
does not depend on the screen scale. Measured live on 2026-12-12 (Tibia for macOS):
- every panel header has the same minimize and close buttons
  (src/data/container_buttons.png, 1.0 on a panel). A panel with slots at a fixed
  offset below them is a container;
- slots are 32 x 32 points, 37 apart, 4 in a row. An empty one always looks the
  same. Containers fill from the front without gaps, so once an empty slot is
  visible there is nothing further down;
- a stack's count is right-aligned, 8 points per digit, always the same pixels.
  A single item shows no count;
- a container inside another one has an extra "up" button and a shorter title, so
  two backpacks of the same kind can still have different headers.

Positions are only good for the image they were found in: panels move when another
one opens, and every moved item shifts the slots. Look again before each drag.
"""

import os
from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image

from src.boots_swap import DATA

COLUMNS, PITCH, SLOT = 4, 37, 32
FIRST_SLOT = (-138, 20)             # from the buttons to the inside of the first slot
TITLE = (-147, 0, 147, 15)          # icon, title and the "up" button if any, from the buttons
PANEL_THRESHOLD = 0.9
EMPTY_THRESHOLD = 0.9
ITEM_THRESHOLD = 0.95               # 0.99+ on the same item, below 0.9 on anything else
TITLE_THRESHOLD = 0.95              # 1.0 on the same one, 0.84 or less on any other
DIGIT_CELL, DIGIT_PITCH = (7, 8), 8  # width with the left outline, height; distance between digits
LAST_DIGIT, DIGITS_TOP = 24, 21     # inside a slot
DIGIT_THRESHOLD, DIGIT_LEAD, DIGIT_DOUBT = 0.8, 0.08, 0.6    # 0.88+ on a digit, below 0.4 without one

ITEMS = {'blank': 'rune_blank.png', 'sudden_death': 'rune_sudden_death.png'}


@dataclass(frozen=True)
class Slot:
    center: tuple               # window points
    item: str = None            # a key of ITEMS, 'other', or None when empty
    count: int = None           # None: not readable (or not an item we know)


@dataclass(frozen=True, eq=False)
class Container:
    title: np.ndarray           # picture of its icon and title
    slots: tuple                # the visible ones, in order
    top: int = 0
    left: int = 0

    @property
    def free(self):
        """Centre of the first empty slot, or None."""
        return next((slot.center for slot in self.slots if slot.item is None), None)

    @property
    def complete(self):
        """Is everything inside visible? Only an empty slot proves it."""
        return self.free is not None

    def stacks(self, item):
        return [slot for slot in self.slots if slot.item == item]

    def total(self, item):
        """How many of `item`; None when a count is unreadable or more may be out of sight."""
        counts = [slot.count for slot in self.stacks(item)]
        return sum(counts) if self.complete and None not in counts else None


@lru_cache(maxsize=None)
def _picture(name):
    with Image.open(os.path.join(DATA, name)) as image:
        return np.asarray(image.convert('RGB'))


@lru_cache(maxsize=1)
def _digits():
    """Ten cells side by side, 0 to 9."""
    strip = np.asarray(Image.open(os.path.join(DATA, 'stack_digits.png')).convert('L'), dtype=np.float32)
    return [strip[:, i * DIGIT_CELL[0]:(i + 1) * DIGIT_CELL[0]] for i in range(10)]


def _alike(a, b):
    """Correlation of two pictures of one size; 0 when one of them is flat."""
    a, b = (np.asarray(v, dtype=np.float32) for v in (a, b))
    if a.shape != b.shape or a.std() == 0 or b.std() == 0:
        return 0.0
    return float(cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED)[0, 0])


def digit_cells(slot):
    """The count's cells of one slot picture, last digit first."""
    gray = slot.astype(np.float32).mean(axis=2)
    width, height = DIGIT_CELL
    lefts = [LAST_DIGIT - DIGIT_PITCH * i for i in range(3)]
    return [gray[DIGITS_TOP:DIGITS_TOP + height, left:left + width] for left in lefts]


def read_count(slot):
    """The stack's count; 1 when none is shown, None when unsure."""
    text = ''
    for cell in digit_cells(slot):
        scores = [_alike(cell, digit) for digit in _digits()]
        best = int(np.argmax(scores))
        if scores[best] >= DIGIT_THRESHOLD and scores[best] - sorted(scores)[-2] >= DIGIT_LEAD:
            text = str(best) + text
        elif scores[best] >= DIGIT_DOUBT:
            return None
        else:
            break
    if not text:
        return 1
    return int(text) if text[0] != '0' and int(text) <= 100 else None


def _is_slot(pixels, x, y):
    """A slot has a dark line above and a light one below; plain panel has neither."""
    if x < 1 or y < 1 or y + SLOT >= pixels.shape[0] or x + SLOT >= pixels.shape[1]:
        return False
    above, below = pixels[y - 1, x:x + SLOT].mean(), pixels[y + SLOT, x:x + SLOT].mean()
    return above < 55 and below > above + 15


def _item(slot):
    if _alike(slot, _picture('container_empty_slot.png')) >= EMPTY_THRESHOLD:
        return None
    for name, file in ITEMS.items():
        if cv2.matchTemplate(slot, _picture(file), cv2.TM_CCOEFF_NORMED).max() >= ITEM_THRESHOLD:
            return name
    return 'other'


def _panels(pixels):
    """Top-left of every panel's buttons."""
    scores = cv2.matchTemplate(pixels, _picture('container_buttons.png'), cv2.TM_CCOEFF_NORMED)
    found = []
    while True:
        _, score, _, (x, y) = cv2.minMaxLoc(scores)
        if score < PANEL_THRESHOLD:
            return sorted(found)
        found.append((x, y))
        scores[max(0, y - 8):y + 8, max(0, x - 8):x + 8] = -1


def slot_picture(pixels, center):
    x, y = int(center[0] - SLOT / 2), int(center[1] - SLOT / 2)
    return pixels[y:y + SLOT, x:x + SLOT]


def find_containers(pixels):
    """Every open container, left to right and top to bottom."""
    panels, found = _panels(pixels), []
    for x, y in panels:
        below = min((py for px, py in panels if abs(px - x) < 60 and py > y), default=pixels.shape[0])
        left, top = x + FIRST_SLOT[0], y + FIRST_SLOT[1]
        if x + TITLE[0] < 0:
            continue
        slots = []
        while top + SLOT < below and all(_is_slot(pixels, left + i * PITCH, top) for i in range(COLUMNS)):
            row = []
            for i in range(COLUMNS):
                center = (left + i * PITCH + SLOT / 2, top + SLOT / 2)
                picture = slot_picture(pixels, center)
                item = _item(picture)
                row.append(Slot(center, item, read_count(picture) if item in ITEMS else None))
            if slots and slots[-1].item is None and row[0].item is not None:
                break               # nothing follows an empty slot: a row cut off by the panel's edge
            slots += row
            top += PITCH
        if slots:
            tx, ty = x + TITLE[0], y + TITLE[1]
            found.append(Container(pixels[ty:ty + TITLE[3], tx:tx + TITLE[2]].copy(), tuple(slots), y, x))
    return found


def same_title(a, b):
    return _alike(a, b) >= TITLE_THRESHOLD

"""End the session when the soft boots wear out.

Worn soft boots have their own sprite. A capture of the boots slot while they
are worn out is saved once (item_templates/worn_soft_boots.png, with the slot's
area inside the PNG like the empty ring slot); while playing, the slot is
compared to it with the ring slot's matcher. Two matching captures in a row,
CHECK_SECONDS apart, mean the boots are worn out.
"""

import json
import os
import tempfile

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from src import screen_reader
from src.boots_swap import slot_empty
from src.auto_rings import EMPTY_THRESHOLD, REGION_METADATA, empty_slot_match

TEMPLATE_PATH = os.path.join(screen_reader.BASE_DIR, "item_templates", "worn_soft_boots.png")
WORN_THRESHOLD = EMPTY_THRESHOLD
CHECK_SECONDS = 10
CONFIRMATIONS = 2
EMPTY_CHECK_SECONDS = 2    # an empty slot is confirmed sooner: without boots no charges are used


def load_worn_boots(region=None, path=None):
    """The saved worn-boots image, or None (missing, or taught on another area)."""
    path = path or TEMPLATE_PATH
    if not os.path.exists(path):
        return None
    try:
        with Image.open(path) as image:
            if region is not None:
                try:
                    if tuple(json.loads(image.info[REGION_METADATA])) != tuple(region):
                        return None
                except (KeyError, TypeError, ValueError):
                    return None
            return image.convert("RGB").copy()
    except OSError:
        return None


def save_worn_boots(image, region=None, path=None):
    path = path or TEMPLATE_PATH
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    metadata = PngInfo()
    if region is not None:
        metadata.add_text(REGION_METADATA, json.dumps(list(region)))
    fd, temporary = tempfile.mkstemp(dir=folder, suffix=".png")
    os.close(fd)
    try:
        image.save(temporary, pnginfo=metadata)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def worn_score(image, template):
    return empty_slot_match(image, template).score


class BootsWatch:
    """check() every tick; True once the slot matched the worn sprite twice in a row."""

    def __init__(self, capture=screen_reader.capture_region, load=load_worn_boots):
        self.capture, self.load = capture, load
        self.reset()

    def reset(self):
        self.next_check = 0
        self.matches = 0
        self.empty_matches = 0
        self.score = None
        self.template = None
        self.status = 'Watching the boots slot'

    @property
    def worn(self):
        """True or False from the last checks; None before the slot was compared."""
        return None if self.score is None else self.matches >= CONFIRMATIONS

    @property
    def fine(self):
        """The last check clearly saw boots that are not worn out: not even a first, unconfirmed match."""
        return self.score is not None and self.matches == 0 and self.empty_matches == 0

    @property
    def empty(self):
        """Nothing in the slot, seen twice in a row."""
        return self.empty_matches >= CONFIRMATIONS

    def recheck(self, at):
        """The boots were just changed: what was seen no longer counts."""
        self.matches, self.empty_matches, self.score, self.next_check = 0, 0, None, at
        self.status = 'Checking the boots slot'

    def check(self, region, now):
        if now < self.next_check:
            return False
        self.next_check = now + CHECK_SECONDS
        if self.template is None:
            self.template = self.load(region)
        if self.template is None:
            self.status = 'No worn-boots image for this boots area: capture it again'
            return False
        image = self.capture(region)
        self.score = worn_score(image, self.template)
        self.empty_matches = self.empty_matches + 1 if slot_empty(image, region) else 0
        if self.score >= WORN_THRESHOLD:
            self.matches += 1
            self.status = f'Boots look worn out (match {self.score:.3f}), confirming'
        elif self.empty_matches:
            self.matches = 0
            self.status = 'No boots on'
            if not self.empty:
                self.next_check = now + EMPTY_CHECK_SECONDS
        else:
            self.matches = 0
            self.status = f'Boots fine (worn match {self.score:.3f})'
        return self.matches >= CONFIRMATIONS

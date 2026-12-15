"""Equip a ring only after two captures match a taught empty equipment slot."""

import os
import time
import json
import tempfile
from dataclasses import dataclass

import numpy as np
import pyautogui
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from src import screen_reader
from src.attempts import Attempts

TEMPLATE_PATH = os.path.join(screen_reader.BASE_DIR, "item_templates", "empty_ring_slot.png")
EMPTY_THRESHOLD = 0.98
# The native capture and the saved reference can differ by a few RGB levels
# even for the same stationary slot. Ignore small per-pixel capture noise;
# keep the match threshold and the high-contrast mismatch check strict.
PIXEL_NOISE_TOLERANCE = 4
REGION_METADATA = "minibot_ring_region"
MAX_ATTEMPTS = 3
SETTLE_SECONDS = 5         # the slot needs a moment after a key
# After 3 failed equips, try again this much later instead of waiting for a click; longer each time, the last repeats.
# Out of rings, 2 min each time pressed the hotkey 105 times in 80 min (2026-12-15).
RING_RETRY_PAUSES = (120, 300, 600, 900)


@dataclass(frozen=True)
class EmptySlotMatch:
    score: float
    raw_score: float
    offset: tuple = (0, 0)


def empty_slot_match(image, template):
    """Allow one screen pixel of capture alignment, keeping full-frame checks."""
    if abs(image.width / image.height - template.width / template.height) > 0.05:
        return EmptySlotMatch(0.0, 0.0)
    pixels = np.asarray(image.convert("RGB").resize(template.size, Image.Resampling.NEAREST))
    b = np.asarray(template.convert("RGB").resize((64, 64), Image.Resampling.NEAREST), dtype=float)

    def score(candidate):
        a = np.asarray(Image.fromarray(candidate).resize((64, 64), Image.Resampling.NEAREST), dtype=float)
        raw_difference = np.abs(a - b).max(axis=2)
        difference = np.maximum(raw_difference - PIXEL_NOISE_TOLERANCE, 0) / 255
        # Keep the colour and high-contrast penalties, including image edges.
        error = max(float(np.sqrt(np.mean(difference ** 2))) * 2,
                    float((raw_difference > 24).mean()))
        return max(0.0, 1.0 - error)

    raw_score = score(pixels)
    best = EmptySlotMatch(raw_score, raw_score)
    if raw_score == 1 or min(template.size) < 8:
        return best
    radius = 1
    try:
        region = json.loads(template.info[REGION_METADATA])
        radius = max(1, min(3, round(template.width / region[2])))
    except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError):
        pass
    height, width = pixels.shape[:2]
    padded = np.pad(pixels, ((radius, radius), (radius, radius), (0, 0)), mode='edge')
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dx == dy == 0:
                continue
            candidate = padded[radius + dy:radius + dy + height, radius + dx:radius + dx + width]
            aligned_score = score(candidate)
            if aligned_score > best.score:
                best = EmptySlotMatch(aligned_score, raw_score, (dx, dy))
    return best


def empty_slot_score(image, template):
    return empty_slot_match(image, template).score


def own_slot_path(slot_id):
    """The picture of an empty slot that the user made a block for."""
    return os.path.join(os.path.dirname(TEMPLATE_PATH), "slots", f"{slot_id}.png")


def load_own_slot(slot_id, region=None):
    return load_empty_slot(region, own_slot_path(slot_id))


def load_empty_slot(region=None, path=None):
    path = path or TEMPLATE_PATH
    if not os.path.exists(path):
        return None
    try:
        with Image.open(path) as image:
            if region is not None:
                try:
                    taught_region = tuple(json.loads(image.info[REGION_METADATA]))
                except (KeyError, TypeError, ValueError):
                    return None
                if taught_region != tuple(region):
                    return None
            return image.convert("RGB").copy()
    except OSError:
        return None


def save_empty_slot(image, region=None, path=None):
    """Save the reference and its selected coordinates in one atomic PNG."""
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


class RingBot:
    """Poll once a second, confirm emptiness twice, and allow equip time to settle."""

    def __init__(self, controls=pyautogui, trace=None, name=None, load=None):
        self.controls = controls
        self.load = load or (lambda region: load_empty_slot(region))
        # How its status lines call it; a ring unless it is another slot.
        self.slot_name, self.one, self.many = (name, name, name) if name else ("ring slot", "the ring", "rings")
        self.trace = trace or (lambda message: None)
        self.reset()

    def reset(self):
        self.next_check = 0
        self.equips = Attempts(MAX_ATTEMPTS, SETTLE_SECONDS, pauses=RING_RETRY_PAUSES)
        self.removals = Attempts(MAX_ATTEMPTS, SETTLE_SECONDS)
        self.empty_frames = 0
        self.setup = None
        self.template = None
        self.nonempty_frames = 0
        self.status = f"Waiting to check {self.slot_name}"
        self._last_detection = None
        self.last_match = None
        self.last_capture_at = None
        self._last_logged = None   # (empty, attempts, score, time) of the last trace line

    @property
    def _no_picture(self):
        return ("Calibrate the empty equipment ring slot first" if self.many == "rings"
                else "Keep a picture of the empty slot first")

    @property
    def paused(self):
        return self.equips.paused

    @property
    def failing(self):
        """No ring went on, after all tries of a round; until one does."""
        return self.equips.rounds > 0

    def coming(self, now):
        """The slot was seen empty, or a ring was just put on: it is not sure yet that one is worn."""
        return not self.paused and (self.empty_frames > 0 or (self.equips.count > 0 and self.equips.settling(now)))

    def run_cycle(self, key, region, should_continue, now=None):
        now = time.monotonic() if now is None else now
        setup = (key, tuple(region) if region else None)
        if setup != self.setup:
            self.reset()
            self.setup = setup
        if self.paused:
            # Out of rings or a missed hotkey can be fixed in the game without
            # touching MiniBot: try again later instead of waiting for a click.
            if not self.equips.pause_over(now):
                return False
            self.equips.resume()
            self.status = f"Retrying {self.many} after a pause"
        if now < self.next_check or not should_continue() or not key or not region:
            return False
        self.next_check = now + 1
        if self.template is None:
            self.template = self.load(region)
        if self.template is None:
            self.status = self._no_picture
            return False
        image = screen_reader.capture_region(region)
        # Focus may change during capture. Do not treat an occluded slot as
        # evidence of a failed attempt or consume another retry in that case.
        if not should_continue():
            return False
        match = empty_slot_match(image, self.template)
        self.last_match = match
        self.last_capture_at = now
        score = match.score
        # Record changes between an occupied-looking crop and a near match,
        # even when both are rejected. Otherwise an old score looks current.
        # Log state changes and big score moves at once. An equipped ring's
        # sprite animates (scores flicker 0.59-0.63 every second), which filled
        # two thirds of the session log; small moves are logged every 30 s.
        empty, last = score >= EMPTY_THRESHOLD, self._last_logged
        if (last is None or (empty, self.equips.count) != last[:2] or abs(score - last[2]) >= 0.15
                or now - last[3] >= 30):
            self._last_logged = (empty, self.equips.count, score, now)
            self.trace(f'Ring detection: empty_match={score:.6f}; raw_match={match.raw_score:.6f}; '
                       f'alignment={match.offset}; threshold={EMPTY_THRESHOLD}; '
                       f'empty={empty}; attempts={self.equips.count}; region={region}')
        if score < EMPTY_THRESHOLD:
            self.empty_frames = 0
            self.nonempty_frames += 1
            if self.nonempty_frames >= 2:
                self.equips.clear()
            self.status = f"Slot does not match empty (match {score:.3f}); no equip action"
            return False
        self.nonempty_frames = 0
        self.empty_frames += 1
        if self.equips.used_up(now):
            pause = self.equips.fail(now)
            self.status = (f"{self.many[:1].upper()}{self.many[1:]} paused: still empty after {MAX_ATTEMPTS} attempts. Check supplies or hotkey; "
                           f"retrying in {pause // 60} min.")
            return False
        self.status = (f"Slot still empty; retry in {max(1, int(self.equips.next_at - now))}s"
                       if self.equips.settling(now) else "Empty slot detected; confirming")
        if self.empty_frames < 2 or self.equips.settling(now) or not should_continue():
            return False
        keys = [part.strip().lower() for part in key.split("+")]
        if len(keys) == 1:
            self.controls.press(keys[0])
        else:
            self.controls.hotkey(*keys)
        self.empty_frames = 0
        self.equips.sent(now)
        self.status = f"Equip attempt {self.equips} sent; checking the slot again"
        return True


    def remove_cycle(self, key, region, should_continue, now=None, drag_off=None):
        """Take the ring off with the unequip hotkey, or without one with drag_off(). Returns True when done.

        If that hotkey toggles, pressing it on an EMPTY slot would put a ring
        on. Press only after two captures in a row show the slot occupied,
        wait 5 s between attempts, and give up after 3 so a misjudged slot
        cannot make the bot flip the ring on and off.
        """
        now = time.monotonic() if now is None else now
        setup = (key, tuple(region) if region else None)
        if setup != self.setup:
            self.reset()
            self.setup = setup
        if now < self.next_check or not should_continue() or not (key or drag_off) or not region:
            return False
        self.next_check = now + 1
        if self.template is None:
            self.template = self.load(region)
        if self.template is None:
            self.status = self._no_picture
            return False
        image = screen_reader.capture_region(region)
        if not should_continue():
            return False
        match = empty_slot_match(image, self.template)
        self.last_match = match
        self.last_capture_at = now
        if match.score >= EMPTY_THRESHOLD:
            self.nonempty_frames = 0
            self.removals.clear()
            self.status = "Ring off while no runes are made" if self.many == "rings" else "Off in this phase"
            return False
        self.empty_frames = 0
        self.nonempty_frames += 1
        if self.removals.used_up(now):
            self.status = f"Could not take {self.one} off after {MAX_ATTEMPTS} attempts; check the hotkey and the room in the backpack"
            return False
        if self.nonempty_frames < 2 or self.removals.settling(now) or not should_continue():
            self.status = ("Rune casting stalled: confirming the ring is on before taking it off" if self.many == "rings"
                           else "Confirming it is on before taking it off")
            return False
        keys = [part.strip().lower() for part in key.split("+")]
        if not key:
            drag_off()
        elif len(keys) == 1:
            self.controls.press(keys[0])
        else:
            self.controls.hotkey(*keys)
        self.nonempty_frames = 0
        self.removals.sent(now)
        self.status = f"Taking {self.one} off (attempt {self.removals}); checking the slot again"
        return True


def rebind_empty_slot(old_region, new_region):
    """Keep a calibration when only the coordinate system of its area changed."""
    image = load_empty_slot(old_region)
    if image is not None:
        save_empty_slot(image, new_region)
    return image is not None


def switch_empty_slot_setup(previous, name):
    """Keep one empty-slot reference per slot and screen setup (see config.switch_area_setup)."""
    home = os.path.dirname(TEMPLATE_PATH)
    def stored(setup):
        return os.path.join(home, "setups", setup.replace("/", "_"))
    def pictures(folder):
        own = os.path.join(folder, "slots")
        return [os.path.basename(TEMPLATE_PATH)] + [
            os.path.join("slots", file) for file in (os.listdir(own) if os.path.isdir(own) else ()) if file.endswith(".png")]
    for source, target in ((home, stored(previous)), (stored(name), home)):
        for picture in pictures(source):
            if os.path.exists(os.path.join(source, picture)):
                os.makedirs(os.path.dirname(os.path.join(target, picture)), exist_ok=True)
                os.replace(os.path.join(source, picture), os.path.join(target, picture))

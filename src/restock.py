"""Swap finished runes for blank ones between the containers you gave a role.

Roles, chosen in the app and saved as a picture of each container's header:
    work     the bag you carry: blanks go in, finished runes come out
    deposit  finished runes go here (several allowed, filled in order)
    supply   blank runes come from here (several allowed)

Seen live on 2026-12-12 (Tibia for macOS):
- a plain drag moves the whole stack, without an amount dialog;
- a finished rune weighs 0.7 oz and a blank 2.1, and one blank makes three runes:
  casting never changes the free capacity, only these moves do;
- a stack that is too heavy is refused as a whole and nothing moves;
- the slots and the capacity number are up to date 0.3 s after the drag.

One move at a time: look, choose (next_move), drag, look again. The moved stack has
to show up on the other side, and the capacity has to change by its weight.
"""

import os
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from src.attempts import Attempts
from src.containers import find_containers, same_title
from src.screen_reader import BASE_DIR

ROLES = {'work': 'Work bag', 'deposit': 'Rune deposit', 'supply': 'Blank supply'}
ROLES_DIR = os.path.join(BASE_DIR, 'item_templates', 'containers')
BLANK, FINISHED = 'blank', 'sudden_death'
WEIGHT = {BLANK: 2.1, FINISHED: 0.7}
RUNES_PER_BLANK = 3
STACK = 100

LOOK_SECONDS = 5            # between looks while making runes
SETTLE_SECONDS = 1          # between a drag and the look that checks it
VERIFY_SECONDS = 5          # a move that has not shown up by then did not happen
MAX_ATTEMPTS = 3            # of one move, and of looks that show too little
CAPACITY_SLACK = 3          # oz: rounding, and a mushroom eaten meanwhile


# --- roles ------------------------------------------------------------------

def load_roles(folder=None):
    """{role: [header pictures]}"""
    folder, roles = folder or ROLES_DIR, {role: [] for role in ROLES}
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        role = name.split('_')[0]
        if role in roles and name.endswith('.png'):
            with Image.open(os.path.join(folder, name)) as image:
                roles[role].append(np.asarray(image.convert('RGB')))
    return roles


def role_of(title, roles):
    return next((role for role, titles in roles.items() if any(same_title(title, t) for t in titles)), None)


def save_role(title, role, folder=None):
    """Give the container with this header a role, or none (None). There is one work bag."""
    folder, roles = folder or ROLES_DIR, load_roles(folder)
    for titles in roles.values():
        titles[:] = [t for t in titles if not same_title(t, title)]
    if role == 'work':
        roles['work'] = []
    if role:
        roles[role].append(title)
    os.makedirs(folder, exist_ok=True)
    for name in os.listdir(folder):
        if name.split('_')[0] in ROLES and name.endswith('.png'):
            os.unlink(os.path.join(folder, name))
    for name, titles in roles.items():
        for number, picture in enumerate(titles, 1):
            Image.fromarray(picture).save(os.path.join(folder, f'{name}_{number}.png'))
    return roles


# --- what is on the screen --------------------------------------------------

@dataclass(frozen=True)
class View:
    work: object = None                 # a Container, or None when it is not in sight
    deposits: tuple = ()
    supplies: tuple = ()
    capacity: int = None                # None: unreadable
    lookalikes: bool = False            # two open containers look like the work bag

    @property
    def blanks(self):
        return self.work.total(BLANK) if self.work else None

    @property
    def finished(self):
        return self.work.total(FINISHED) if self.work else None


def view_of(pixels, roles, capacity):
    named = {role: [] for role in ROLES}
    for container in find_containers(pixels):
        role = role_of(container.title, roles)
        if role:
            named[role].append(container)
    bags = named['work']
    return View(bags[0] if len(bags) == 1 else None, tuple(named['deposit']), tuple(named['supply']), capacity,
                len(bags) > 1)


def capture_supplies(capacity_region):
    """(pixels with one per point, free capacity or None), both from the same capture."""
    from src.boots_swap import in_points
    from src.screen_reader import read_image
    from src.window_capture import capture_window_area, find_game_window
    window = find_game_window()
    image = window and capture_window_area((window.left, window.top, window.width, window.height), window.window_id)
    if image is None:
        raise RuntimeError('Could not capture the Tibia window')
    scale, capacity = image.width / window.width, None
    if capacity_region:
        left, top, width, height = (round(v * scale) for v in capacity_region)
        capacity, _, _ = read_image(image.crop((left, top, left + width, top + height)), 'capacity', round(scale))
    return in_points(image, scale), capacity


# --- choosing a move --------------------------------------------------------

@dataclass(frozen=True)
class Move:
    item: str
    count: int
    start: tuple
    end: tuple

    @property
    def ounces(self):
        """How the free capacity changes."""
        return self.count * WEIGHT[self.item] * (1 if self.item == FINISHED else -1)

    def __str__(self):
        return (f'{self.count} finished runes to the deposit' if self.item == FINISHED
                else f'{self.count} blank runes to the work bag')


@dataclass(frozen=True)
class Done:
    reason: str = ''


@dataclass(frozen=True)
class Failed:
    reason: str
    look_again: bool = False            # may be a bad moment (a panel being redrawn, a tooltip)


def _place(containers, item, count):
    """Where to drop a stack: on one it fits into, else on an empty slot. Never on another item,
    which could be a backpack and swallow it."""
    for container in containers:
        for slot in container.stacks(item):
            if slot.count is not None and slot.count + count <= STACK:
                return slot.center
    return next((container.free for container in containers if container.free), None)


def next_move(view):
    """Move, Done or Failed for what is in sight now.

    1. Deposit full stacks of finished runes.
    2. Pull the biggest stack of blanks that fits.
    3. When none fits, deposit the rest of the finished runes too, if that makes room
       for one or there is nothing left to cast with.
    """
    if view.work is None:
        return Failed('two open containers look like the work bag' if view.lookalikes
                      else 'the work bag is not in sight', True)
    stacks = view.work.stacks(FINISHED) + view.work.stacks(BLANK)
    if any(slot.count is None for slot in stacks):
        return Failed('a stack count in the work bag cannot be read', True)
    blanks = sum(slot.count for slot in view.work.stacks(BLANK))

    def stop(reason, look_again=False):
        """Blanks in the bag are enough to go on, whatever else is wrong."""
        return Done(reason) if blanks else Failed(reason, look_again)

    def deposit(slot):
        if not view.deposits:
            return stop('the rune deposit is not in sight', True)
        place = _place(view.deposits, FINISHED, slot.count)
        return Move(FINISHED, slot.count, slot.center, place) if place else stop('the rune deposit is full')

    finished = sorted(view.work.stacks(FINISHED), key=lambda slot: -slot.count)
    if finished and finished[0].count == STACK:
        return deposit(finished[0])

    if not view.supplies:
        return stop('the blank supply is not in sight', True)
    supply = [slot for container in view.supplies for slot in container.stacks(BLANK)]
    if not supply:
        # A full panel without blanks may hide some further down.
        return stop('the blank supply is empty' if all(c.complete for c in view.supplies)
                    else 'no blank runes in sight in the supply')
    supply = [slot for slot in supply if slot.count is not None]
    if not supply:
        return stop('a stack count in the blank supply cannot be read', True)
    if view.capacity is None:
        return stop('the free capacity cannot be read', True)

    # The finished runes need more slots than the blanks they are made from.
    slots = len(view.work.slots)

    def fits(slot, capacity):
        made = -(-(blanks + slot.count) * RUNES_PER_BLANK // STACK)
        return slot.count * WEIGHT[BLANK] <= capacity and (not blanks or made + 1 <= slots)

    fitting = [slot for slot in supply if fits(slot, view.capacity)]
    if fitting:
        best = max(fitting, key=lambda slot: slot.count)
        place = _place([view.work], BLANK, best.count)
        return Move(BLANK, best.count, best.center, place) if place else stop('the work bag is full')
    if finished:
        freed = view.capacity + sum(slot.count for slot in finished) * WEIGHT[FINISHED]
        if not blanks or any(fits(slot, freed) for slot in supply):
            return deposit(finished[0])
    return stop('no stack of blanks fits in the free capacity')


# --- doing it ---------------------------------------------------------------

def _in_sight(containers, item):
    """How many are visible; None when a count is unreadable."""
    counts = [slot.count for container in containers for slot in container.stacks(item)]
    return None if None in counts else sum(counts)


def _amounts(view, move):
    """(in the place the move takes from, in the place it goes to)"""
    work = [view.work] if view.work else []
    if move.item == FINISHED:
        sides = work, view.deposits
    else:
        sides = view.supplies, work
    return tuple(_in_sight(side, move.item) if side else None for side in sides)


@dataclass
class Restock:
    """step() until `result` is Done or Failed. At most one drag per step."""
    capture: object = capture_supplies  # capture_supplies(region) -> (pixels, capacity)
    load: object = load_roles
    moves: list = field(default_factory=list)

    def __post_init__(self):
        self.reset()

    def reset(self):
        self.roles = self.load()
        self.moves = []
        self.result = None
        self.status = 'Looking at the containers'
        self.pending = None             # (Move, the View before it, when it was sent)
        self.tries = Attempts(MAX_ATTEMPTS)      # of the move that is due
        self.bad_looks = 0
        self.next_step = 0

    def look(self, region):
        pixels, capacity = self.capture(region)
        return view_of(pixels, self.roles, capacity)

    def _finish(self, result):
        self.result, self.pending = result, None
        if isinstance(result, Done):
            self.status = 'Restocked' + (f' ({result.reason})' if result.reason else '')
        else:
            self.status = result.reason[:1].upper() + result.reason[1:]

    def error(self, exc, now):
        """A look or a drag raised. Try again a few times, then give up."""
        self.next_step = now + LOOK_SECONDS
        self.bad_looks += 1
        if self.bad_looks >= MAX_ATTEMPTS:
            self._finish(Failed(f'could not look at or move the runes: {exc}'))

    def _check(self, view, now):
        """Did the pending move happen? True, or False while it is unclear or after giving up."""
        move, before, sent = self.pending
        (source, target), (old_source, old_target) = _amounts(view, move), _amounts(before, move)
        known = None not in (source, target, old_source, old_target)
        left = known and source == old_source - move.count
        arrived = known and target == old_target + move.count
        weighed = None                  # unknown
        if None not in (view.capacity, before.capacity):
            change = view.capacity - before.capacity
            weighed = abs(change - move.ounces) <= CAPACITY_SLACK
        # In a panel that is cut off, a stack that leaves brings a hidden one into view:
        # then the capacity is the proof.
        if arrived and (weighed or (left and weighed is None)):
            self.pending = None
            self.tries.clear()
            self.moves.append(move)
            return True
        if now - sent < VERIFY_SECONDS:
            return False                # slots and capacity may lag behind
        if arrived and left:
            self._finish(Failed(f'the free capacity changed by {change} oz instead of {move.ounces:.0f}: '
                                f'are the deposit and the supply outside your inventory?'))
            return False
        if known and source == old_source and target == old_target:
            self.pending = None         # nothing moved: choose again
            if self.tries.used_up(now):
                self._finish(Failed(f'moving {move} did not work in {MAX_ATTEMPTS} tries'))
            return False
        self._finish(Failed(f'could not confirm the move of {move}'))
        return False

    def step(self, region, drag, now, log=lambda text: None):
        """Look once, and drag if a move is due. Returns whether the mouse was used."""
        if self.result is not None or now < self.next_step:
            return False
        self.next_step = now + SETTLE_SECONDS
        view = self.look(region)
        if self.pending:
            if self._check(view, now):
                log(f'Restock: moved {self.moves[-1]}'
                    + (f' (capacity {view.capacity})' if view.capacity is not None else ''))
            elif self.pending or self.result:
                return False
        move = next_move(view)
        if isinstance(move, Failed) and move.look_again and self.bad_looks < MAX_ATTEMPTS - 1:
            self.bad_looks += 1
            self.status = f'{move.reason[:1].upper()}{move.reason[1:]}, looking again'
            return False
        if not isinstance(move, Move):
            self._finish(move)
            return False
        self.bad_looks = 0
        self.tries.sent(now)
        self.status = f'Moving {move}' + (f' (try {self.tries})' if self.tries.count > 1 else '')
        drag(move.start, move.end)
        self.pending = (move, view, now)
        return True

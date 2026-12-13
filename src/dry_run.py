"""Try a routine without the game: the real BotRunner, a made-up game and a clock that runs as fast as it can.

    python -m src.dry_run < question.json

It always runs in a process of its own (see ask()), because it puts the made-up game in
place of what captures the screen. Nothing here can press a key, move the mouse, log out,
put the Mac to sleep or write to the log of a real session.

The game it makes up is simple, and the page says so: mana and soul come back evenly, each
rune cast uses a blank, a ring lasts RING_MINUTES and soft boots BOOTS_MINUTES.
"""

import json
import os
from pathlib import Path
import random
import subprocess
import sys
import threading
from types import SimpleNamespace

TICK = 0.25                 # seconds
MOST_HOURS = 12
MOST_STEPS = 300            # of the list that is shown
RING_MINUTES = 20
BOOTS_MINUTES = 240
POTION_MANA = 150
RESTOCK_SECONDS = 70
CARRIED = 60                # blank runes fetched at once
ANSWER_SECONDS = 60
CHAT_LINES = 8
# What the session starts with. The page may send others.
START = {'mana': 500, 'soul': 100, 'blanks': 60, 'supply': 300, 'manaPerMinute': 900, 'soulPerMinute': 4,
         'bootsMinutes': BOOTS_MINUTES, 'spareBoots': 0,
         'writesAfter': 0, 'answerAfter': 0}        # minutes; 0: nobody writes, you never answer


class DryRunFailed(Exception):
    """Its text is for the user."""


def ask(values, start):
    """The answer of a process of its own."""
    question = json.dumps({'values': values, 'start': start})
    try:
        done = subprocess.run([sys.executable, '-m', 'src.dry_run'], input=question, capture_output=True, text=True,
                              cwd=Path(__file__).resolve().parent.parent, timeout=ANSWER_SECONDS)
    except subprocess.TimeoutExpired:
        raise DryRunFailed('The dry run took too long.') from None
    if done.returncode:
        raise DryRunFailed(f"The dry run failed: {(done.stderr.strip().splitlines() or ['no reason given'])[-1]}")
    return json.loads(done.stdout)


def _normal(key):
    return '+'.join(part.strip() for part in key.lower().split('+'))


class World:
    """The made-up game."""

    def __init__(self, values, start):
        self.now, self.values = 0.0, values
        self.mana, self.soul = float(start['mana']), float(start['soul'])
        self.blanks, self.supply, self.finished = start['blanks'], start['supply'], 0
        self.mana_rate, self.soul_rate = start['manaPerMinute'] / 60, start['soulPerMinute'] / 60
        spells = values['routine']['spells']
        self.spells = {_normal(spell['hotkey']): spell for spell in spells}
        self.most_mana = max([2000, self.mana, *(2 * (spell['mana'] or 0) for spell in spells)])
        self.slots = {}                     # {area: is something in it}
        self.boots, self.boots_left, self.spare = 'fine', start['bootsMinutes'] * 60.0, start['spareBoots']
        self.ring_until, self.draft = 0.0, ''
        self.count, self.phase = {}, None
        self.lines = ['You: exura']         # Local Chat
        self.writes_at = start['writesAfter'] * 60 or None
        self.answer_at = self.writes_at and start['answerAfter'] and self.writes_at + start['answerAfter'] * 60
        self.ring = self._area('ring_region', 0)
        self._area('boots_region', 1)
        for number, name in enumerate(('mana', 'soul', 'capacity'), 2):
            self._area(f'{name}_region', number)
        self.keys = {}                      # {hotkey: what it does}
        self._slot_keys(self.ring, values['ring_key'], values['ring_unequip_key'], 'Ring put on')
        for number, item in enumerate(values['routine'].get('own', []), 10):
            if item['kind'] == 'slot':
                area = self._area(f"slot_{item['id']}_region", number)
                self._slot_keys(area, item['hotkey'], item.get('offHotkey') or '', f"{item['name']} put on")
            elif item['kind'] == 'press':
                gives = any(c['sensor'] == 'mana' and c['op'] == '<' for c in item['when'])
                self.keys.setdefault(_normal(item['hotkey']), lambda item=item, gives=gives: self._drink(item, gives))

    def _area(self, key, number):
        """Where nothing is chosen yet, the made-up game has a place for it."""
        area = (2000 + 50 * number, 400, 32, 32)
        self.values[key] = dict(zip(('left', 'top', 'width', 'height'), area))
        self.slots[area] = False
        return area

    def _slot_keys(self, area, on, off, words):
        def put_on():
            if on and _normal(on) == _normal(off or '') and self.slots[area]:
                return take_off()           # one key for both
            self.slots[area] = True
            self._counted(words)
            if area == self.ring:
                self.ring_until = self.now + RING_MINUTES * 60

        def take_off():
            self.slots[area] = False
        if off:
            self.keys[_normal(off)] = take_off
        if on:
            self.keys[_normal(on)] = put_on

    def _counted(self, what):
        self.count[what] = self.count.get(what, 0) + 1

    def _say(self, line):
        self.lines = [*self.lines, line][-CHAT_LINES:]

    def read(self):
        """In the place of src.chat.ChatReader."""
        from src.chat import Look, Row
        return Look('You', tuple(Row(line, None) for line in self.lines))

    def notified(self, text, urgent):
        self._counted('Notifications')
        return SimpleNamespace(state='sent', over=lambda: None)

    def _drink(self, item, gives):
        self._counted(item['name'])
        if gives:
            self.mana = min(self.most_mana, self.mana + POTION_MANA)

    def pass_time(self):
        self.now += TICK
        self.mana = min(self.most_mana, self.mana + self.mana_rate * TICK)
        self.soul = min(200, self.soul + self.soul_rate * TICK)
        if self.writes_at and self.now >= self.writes_at:
            self.writes_at = None
            self._say('Somebody: hello')
        if self.answer_at and self.now >= self.answer_at:
            self.answer_at = None
            self._say('You: hi')
        if self.slots[self.ring] and self.now >= self.ring_until:
            self.slots[self.ring] = False
        if self.boots == 'fine':
            self.boots_left -= TICK
            if self.boots_left <= 0:
                self.boots = 'worn'

    # --- what the bot does

    def press(self, key):
        key = _normal(key)
        if key == 'enter':
            self.draft = ''
            self._counted('Messages')
        elif key in self.keys:
            self.keys[key]()

    def cast(self, key):
        """Also what blocks of the user press."""
        spell = self.spells.get(_normal(key))
        if not (spell and self.phase() and self.phase().spell and _normal(self.phase().spell.key) == _normal(key)):
            return self.press(key)
        cost = spell['mana'] or 0
        if self.mana < cost or self.soul < (spell['soul'] or 0) or (spell['makesRune'] and not self.blanks):
            self._counted('Refused casts')
            return None
        self.mana -= cost
        self.soul -= spell['soul'] or 0
        self._counted(spell['name'])
        self._say(f'You [{round(self.now)}]: exura')       # every cast shows in the chat, and no two lines are the same
        if spell['makesRune']:
            self.blanks, self.finished = self.blanks - 1, self.finished + 3
        return None

    def write(self, text):
        self.draft += text

    def eat(self, key):
        self._counted('Meals')

    def drag(self, start, end):
        if start == 'spare':
            self.boots, self.spare, self.boots_left = 'fine', self.spare - 1, BOOTS_MINUTES * 60.0
            return
        area = next((area for area in self.slots if area[0] <= start[0] <= area[0] + area[2]), None)
        if area == tuple(self.values['boots_region'][k] for k in ('left', 'top', 'width', 'height')):
            if self.boots == 'fine':        # a pair that is taken off can go on again, with the time it has left
                self.boots, self.saved = 'off', self.boots_left
        elif area:
            self.slots[area] = False

    def spare_in_sight(self, pixels):
        if self.boots == 'off':
            return 'spare'
        return 'spare' if self.spare > 0 else None

    def swap(self, start, end):
        if start == 'spare' and self.boots == 'off':
            self.boots, self.boots_left = 'fine', self.saved
            return
        self.drag(start, end)


class MadeUpRestock:
    """In the place of src.restock.Restock: takes its time, then the blanks are there."""

    def __init__(self, world):
        self.world = world
        self.reset()

    def reset(self):
        self.result, self.status, self.since = None, 'Looking at the containers', None

    def look(self, region):
        world = self.world
        return SimpleNamespace(blanks=world.blanks, finished=world.finished, capacity=300, work=True)

    def error(self, exc, now):
        raise exc

    def step(self, region, drag, now, log=lambda text: None):
        from src.restock import Done, Failed
        world = self.world
        if self.since is None:
            self.since = now
        if self.result is not None or now - self.since < RESTOCK_SECONDS:
            return False
        fetched = min(CARRIED, world.supply)
        world.finished = 0
        if fetched:
            world.blanks, world.supply = world.blanks + fetched, world.supply - fetched
            world._counted('Restocked')
            self.result, self.status = Done(''), 'Restocked'
        else:
            self.result = Failed('no blank runes left in the supply')
        return False


def run(values, start, most_hours=MOST_HOURS):
    """What happens, from the start to the end of the session or for `most_hours`."""
    from src import auto_boots, auto_rings, boots_swap, screen_reader, session_log
    from src.game_context import GameContext
    from src.managers.bot_runner import FEATURES, BotRunner
    from src.session_activity import SessionActivity

    world = World(values, {**START, **start})
    luck = random.Random(1)                 # the same routine gives the same answer
    empty = auto_rings.EmptySlotMatch
    session_log._logger = SimpleNamespace(info=lambda *args: None)
    auto_rings.load_empty_slot = lambda region=None, path=None: 1
    auto_rings.empty_slot_match = lambda filled, template: empty(0.2, 0.2) if filled else empty(1.0, 1.0)
    screen_reader.capture_region = lambda area: world.slots[tuple(area)]
    screen_reader.read_region = lambda region, font: (
        {'mana': int(world.mana), 'soul': int(world.soul)}.get(font, 100), 'made up', 3)
    auto_boots.worn_score = lambda image, template: 1.0 if image == 'worn' else 0.3
    auto_boots.slot_empty = lambda image, region: image == 'off'
    boots_swap.find_spare = world.spare_in_sight
    boots_swap.none_left = lambda pixels: world.spare_in_sight(pixels) is None

    controls = SimpleNamespace(press=world.press, hotkey=lambda *keys: world.press('+'.join(keys)), write=world.write,
                               keyDown=lambda key: world._counted('Turns'), keyUp=lambda key: None, release_owned_keys=lambda: None)
    features = SimpleNamespace(
        controls=controls, eat_food=world.eat, make_rune=world.cast, drag_item=world.swap,
        random_interval=lambda low, high: luck.uniform(low, high) if high > low else low,
        timed_logout=lambda: True, bed_logout=lambda place, log: True, sleep_computer=lambda: 'The Mac goes to sleep')
    stop, clock = threading.Event(), (lambda: world.now)
    runner = BotRunner(
        features, auto_rings.RingBot(controls=controls), lambda: values,
        lambda: {*FEATURES, *(f"own:{item['id']}" for item in values['routine'].get('own', []))}, stop, lambda text: None, clock=clock,
        get_context=lambda: GameContext(observed_at=world.now, focused=True, turn_ready=True, chat_ready=True, activity_ready=True,
                                        last_user_input=-1000, chat_draft=world.draft, input_monitoring=True),
        on_incident=lambda reason, kind, details: None, activity=SessionActivity(lambda text: None, clock=clock, rng=luck, controls=controls),
        boots=auto_boots.BootsWatch(capture=lambda region: world.boots, load=lambda region: 1),
        boots_swap=boots_swap.BootsSwap(capture=lambda: 1), restock=MadeUpRestock(world),
        chat=world,
        send=world.notified)
    world.phase = lambda: runner.phase
    runner.listening.conversation.colour = lambda row: 'near'      # never look at the real screen

    steps, more, entered = [{'phase': runner.phase.id, 'label': runner.phase.label, 'at': 0, 'why': 'the session starts'}], 0, runner.record.entered

    def note(change):
        nonlocal more
        entered(change)
        if len(steps) < MOST_STEPS:
            steps.append({'phase': change.target.id, 'label': change.target.label, 'at': round(world.now), 'why': change.reason})
        else:
            more += 1
    runner.record.entered = note
    while not stop.is_set() and world.now < most_hours * 3600:
        world.pass_time()
        runner.tick()
    return {'steps': steps, 'more': more, 'seconds': round(world.now), 'ended': stop.is_set(), 'runes': runner.record.runes,
            'count': world.count, 'left': {'mana': int(world.mana), 'soul': int(world.soul), 'blanks': world.blanks, 'supply': world.supply},
            'errors': sorted({f'{name}: {text}' for name, text in runner.errors.items()})}


def main():
    import pyautogui

    def never(*args, **kwargs):
        raise RuntimeError('a dry run must not touch the keyboard or mouse')
    for name in ('press', 'hotkey', 'write', 'typewrite', 'keyDown', 'keyUp', 'click', 'moveTo', 'dragTo', 'mouseDown', 'mouseUp'):
        setattr(pyautogui, name, never)
    os.nice(10)                             # a real session goes first
    question = json.load(sys.stdin)
    json.dump(run(question['values'], question['start']), sys.stdout)


if __name__ == '__main__':
    main()

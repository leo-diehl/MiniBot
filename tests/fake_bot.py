"""The real App with a drawn game instead of Tibia: no key is sent and nothing of the screen is captured.

    python -m tests.fake_bot [port]

Used by web/e2e/live.spec.ts, by tests/test_app.py, and to try the page by hand without Tibia.
Everything it saves goes to a temporary folder.
"""

import heapq
import itertools
from pathlib import Path
import shutil
import sys
import tempfile
import time
from types import SimpleNamespace

import numpy as np
from PIL import Image

from src import (auto_boots, auto_rings, chat, client_restart, containers, digit_reader, incidents, notify, restock, screen_reader,
                 session_log, window_capture)
from src.game_context import GameContext
from src.managers import config_manager as config
from src.chat import Look, Row
from src.web_bridge import WebBridge
from src.window_capture import GameWindow
from tests.test_restock import BLANK, SD, Game

WIDTH, HEIGHT = 1000, 700
CONTAINERS = (600, 220)                                 # where the drawn containers start
PLACES = {'mana': (900, 60), 'soul': (900, 80), 'capacity': (900, 100), 'food': (40, 660)}    # right end of each number
RING, BOOTS, AMULET = (860, 120, 32, 32), (900, 120, 32, 32), (820, 120, 32, 32)
BED = (300, 300, 30, 30)
SIGNATURE = {'width': WIDTH, 'height': HEIGHT, 'scale': 1}


GLYPHS = [glyph.split() for glyph in (
    '01110 10001 10001 10001 10001 10001 01110', '00100 01100 00100 00100 00100 00100 01110',
    '01110 10001 00001 00010 00100 01000 11111', '11110 00001 00001 01110 00001 00001 11110',
    '00010 00110 01010 10010 11111 00010 00010', '11111 10000 11110 00001 00001 10001 01110',
    '01110 10000 10000 11110 10001 10001 01110', '11111 00001 00010 00100 00100 01000 01000',
    '01110 10001 10001 01110 10001 10001 01110', '01110 10001 10001 01111 00001 00001 01110')]


def digits(text):
    """A number as pixels: 5 x 7 digits, 8 apart."""
    pixels = np.zeros((12, 8 * len(text) + 4, 3), np.uint8)
    for i, digit in enumerate(text):
        pixels[2:9, 3 + 8 * i:8 + 8 * i] = np.array([[255 * int(c) for c in row] for row in GLYPHS[int(digit)]])[..., None]
    return pixels


def number_area(name, length):
    x, y = PLACES[name]
    return x - 8 * length - 4, y, 8 * length + 4, 12


def region(x, y, w, h):
    return {'left': x, 'top': y, 'width': w, 'height': h, 'window': SIGNATURE}


ME = 'Orla Venn'
SAVED = {
    'area_space': 'window', 'area_setup': config.setup_name(SIGNATURE),
    'rune_enabled': True, 'rune_key': 'F11', 'rune_mana_enabled': True, 'rune_mana_cost': 985,
    'rune_fallback_key': 'F12', 'rune_fallback_mana_cost': 440, 'rune_soul_enabled': True, 'rune_soul_minimum': 5,
    'rune_soul_mode': 'alternate', 'logout_timer_minutes': 245, 'timer_enabled': True, 'food_enabled': True,
    'foods': [{'key': 'F9', 'region': None}], 'ring_key': 'F8', 'food_interval': 20,
    'mana_region': region(*number_area('mana', 4)), 'soul_region': region(*number_area('soul', 3)),
}


class FakeGame:
    """Mana that comes back quickly, and spells that use it. Attributes can be changed from a test."""

    def __init__(self):
        self.bags = Game(400, work=[(SD, 27), (BLANK, 53)], supply=[(BLANK, 100)], deposit=[(SD, 68)])
        self._mana, self._read_at = 700.0, time.monotonic()
        self.soul, self.focused, self.refuses, self.food = 112, True, False, 35
        self.amulet, self.lines, self.private = False, [], set()
        self.draft, self.mute = '', False       # the box of the chat; mute: it takes no Enter
        self.keys, self.phone, self.confirmed, self.offline = True, [], False, False
        self.ring, self.rings, self.open, self.size, self.pressed = False, True, True, (WIDTH, HEIGHT), []
        self.clicks = []                        # (x, y, button, held keys)

    @property
    def mana(self):
        now = time.monotonic()
        self._mana = min(2310, self._mana + 60 * (now - self._read_at))     # faster, and no two readings agree
        self._read_at = now
        return self._mana

    @mana.setter
    def mana(self, value):
        self._mana, self._read_at = value, time.monotonic()

    def press(self, key):
        self.pressed.append(key)
        if key == 'backspace':
            self.draft = self.draft[:-1]
        if key == 'enter' and not self.mute:
            self._said(self.draft)
        if key == 'f8' and self.rings:
            self.ring = True
        if key == 'f6':
            self.amulet = True
        if key == 'shift+f6':
            self.amulet = False
        if key == 'f5':
            self.mana += 300
        cost, soul = {'f11': (985, 5), 'f12': (440, 0)}.get(key, (0, 0))
        if cost and not self.refuses and self.mana >= cost and (self.soul or 0) >= soul:
            self.mana -= cost
            self.soul = self.soul and self.soul - soul
            self.written = ME, {'f11': 'adori gran mort', 'f12': 'utana vid'}[key]

    def type(self, text):
        self.draft += text

    def _said(self, text):
        if text.startswith('@') and text.count('@') > 1:
            _, name, text = text.split('@', 2)
            self.written = ME, text.strip(), True
            self.draft = f'@{name}@ '
        elif text:
            self.written = ME, text.removeprefix('#s ')
            self.draft = ''

    @property
    def written(self):
        return self.lines[-1:]

    @written.setter
    def written(self, what):
        """(name, text), or (name, text, True) for a private message."""
        name, text, *private = what
        self.lines = [*self.lines, f'{time.strftime("%H:%M")} {name} [60]: {text}']
        if private and private[0]:
            self.private.add(self.lines[-1])

    def pushover(self, path, data=None):
        """In the place of src.notify._ask."""
        if self.offline:
            raise notify.NotSent('Pushover could not be reached. Is this Mac online?')
        if path == 'messages.json':
            self.phone.append({name: value for name, value in data.items() if name not in ('user', 'token')})
            return {'status': 1, **({'receipt': 'r1'} if data.get('priority') == 2 else {})}
        if path.endswith('cancel.json'):
            self.phone.append('called off')
        return {'status': 1, 'acknowledged': int(self.confirmed)}

    def chat(self):
        return Look(ME, tuple(Row(line, (185, 900 + 14 * n, 1170, 14)) for n, line in enumerate(self.lines)))

    def drag(self, start, end):
        x, y = CONTAINERS
        self.bags.drag((start[0] - x, start[1] - y), (end[0] - x, end[1] - y))

    def picture(self):
        width, height = self.size
        wider, higher = width - WIDTH, height - HEIGHT      # panels keep to the edges of the window
        pixels = np.full((height, width, 3), 45, np.uint8)
        x, y = CONTAINERS
        drawn = self.bags.picture()[:HEIGHT - y, :WIDTH - x]
        pixels[y:y + drawn.shape[0], x:x + drawn.shape[1]] = drawn
        values = {'mana': int(self.mana), 'soul': self.soul, 'capacity': int(self.bags.capacity), 'food': self.food}
        for name, value in values.items():
            if value is not None:
                text = digits(str(value))
                left, top = PLACES[name][0] - text.shape[1], PLACES[name][1]
                left, top = (left, top + higher) if name == 'food' else (left + wider, top)
                pixels[top:top + 12, left:left + text.shape[1]] = text
        for (left, top, w, h), filled in ((RING, self.ring), (BOOTS, True), (AMULET, self.amulet)):
            left += wider
            pixels[top:top + h, left:left + w] = np.arange(w)[None, :, None] * 3 + 20
            if filled:
                pixels[top + 8:top + 24, left + 6:left + 26] = (190, 150, 60)
        return Image.fromarray(pixels)


class Loop:
    """In the window's place: runs things later, and the App's own work in between."""

    def __init__(self):
        self._due, self._numbers = [], itertools.count()

    def after(self, ms, function):
        number = next(self._numbers)
        heapq.heappush(self._due, (time.monotonic() + ms / 1000, number, function))
        return number

    def after_cancel(self, number):
        self._due = [entry for entry in self._due if entry[1] != number]
        heapq.heapify(self._due)

    def run_due(self):
        while self._due and self._due[0][0] <= time.monotonic():
            heapq.heappop(self._due)[2]()


class FakeObserver:
    def __init__(self, game):
        self.game, self.context = game, GameContext()

    def poll(self):
        self.context = GameContext(observed_at=time.monotonic(), focused=self.game.focused, input_monitoring=True,
                                   chat_ready=True, turn_ready=True, chat_draft=self.game.draft)
        return self.context

    def close(self):
        pass


def install(game, folder, put=setattr):
    """Point everything that reads the screen or a file at the drawn game and `folder`. `put` can undo it later."""
    folder = Path(folder)

    def find_window(*args, **kwargs):
        return GameWindow(1, 0, 0, *game.size) if game.open else None

    def capture(rect, window_id):
        x, y, w, h = (round(v) for v in rect)
        return game.picture().crop((x, y, x + w, y + h))

    put(config, 'SETUP_FILE', str(folder / 'setup.json'))
    put(session_log, 'LOG_PATH', folder / 'session.log')
    put(session_log, '_logger', None)
    put(incidents, 'INCIDENT_DIR', folder / 'incidents')
    put(incidents, 'capture_game', lambda path: (game.picture().save(path), str(path))[1])
    put(incidents, '_last', {})
    put(chat.ChatReader, 'read', lambda reader: game.chat() if game.open else None)
    put(chat, 'kind_of', lambda row: 'private' if row.text in game.private else 'near')
    put(notify, '_ask', lambda *args: game.pushover(*args))
    put(notify, '_saved', lambda account: f'the {account} key' if game.keys else None)
    put(notify, '_keys', None)
    put(notify, '_keys_at', float('-inf'))
    put(notify, 'LOOK_AGAIN', 0)
    put(notify, 'ASK_SECONDS', 0.1)
    put(incidents, 'game_state', lambda *args: {'pid': 1, 'title': f'Tibia - {ME}', 'in_game': True} if game.open else None)
    # The real Tibia next to it must never be quit or opened (2026-12-15).
    put(client_restart, '_app', lambda pid: None)
    put(client_restart.Client, 'open_launcher', lambda client: (_ for _ in ()).throw(RuntimeError('the fake bot opens no apps')))
    put(client_restart.Client, 'to_front', lambda client: None)
    put(auto_rings, 'TEMPLATE_PATH', str(folder / 'ring.png'))
    put(auto_boots, 'TEMPLATE_PATH', str(folder / 'boots.png'))
    put(restock, 'ROLES_DIR', str(folder / 'containers'))
    put(screen_reader, 'DEBUG_DIR', str(folder))
    put(screen_reader, 'TEMPLATE_DIR', str(folder / 'digits'))
    put(digit_reader, 'MODEL_DIR', str(folder / 'models'))
    put(window_capture, 'find_game_window', find_window)
    put(window_capture, 'capture_window_area', capture)
    put(window_capture, 'windows_over', lambda window: [])
    put(window_capture, 'window_signature', lambda *args: game.open and {**SIGNATURE, 'width': game.size[0], 'height': game.size[1]} or None)
    put(screen_reader, 'capture_region', lambda area: capture(area, 1))
    for font, known in (('mana', '0123456789'), ('soul', '0123456789'), ('capacity', '0123456789'), ('food', '01235689')):
        for digit in known:
            mask = screen_reader.binarize(Image.fromarray(digits(digit)), screen_reader.THRESHOLDS[font])
            for box in screen_reader.split_number_digits(mask, font):
                screen_reader.save_template(font, digit, screen_reader.crop_box(mask, box))


def make_app(game, loop, saved=SAVED):
    from src.app import App
    config.save_config(saved)
    app = App(loop.after, loop.after_cancel)
    controls = SimpleNamespace(press=game.press, hotkey=lambda *keys: game.press('+'.join(keys)), write=game.type, type_text=game.type,
                               release_owned_keys=lambda: None)
    app.keyboard = app.ring_bot.controls = app.feature_manager.controls = controls
    app.feature_manager.logout_bot.controls = controls
    app.feature_manager.drag_item = game.drag
    app.feature_manager.click_window = lambda x, y, button, held=(): game.clicks.append(
        (round(x * game.size[0]), round(y * game.size[1]), button, list(held)))
    app.feature_manager.to_front = lambda: setattr(game, 'focused', True)
    app.feature_manager.timed_logout = lambda: True
    app.feature_manager.test_bed = lambda bed: ('Dialog found, and closed with Escape.', game.picture())
    app.observer = FakeObserver(game)
    app.game_in_front = lambda: game.focused
    return app


def main(port):
    game, loop, folder = FakeGame(), Loop(), tempfile.mkdtemp(prefix='minibot-')
    install(game, folder)
    app = make_app(game, loop)
    bridge = WebBridge(app, to_front=lambda: setattr(game, 'focused', True))
    ordinary = bridge.commands

    def change(body):
        for name, value in body.items():
            setattr(game, name, value)

    def incident(body):
        incidents.report(body['title'], app.runner.diagnostic_snapshot() if app.runner else {}, kind=body['kind'], background=False)

    def reset(body):
        """Everything as at the start, for the next test."""
        from src.managers.settings_manager import SettingsManager
        app.stop_bot()
        app.screen.cancel_test()
        game.__init__()
        incidents._last.clear()          # or a second report of one kind is skipped for 5 minutes
        for name in ('incidents', 'sessions', 'containers', 'ring.png', 'boots.png', 'ring.json', 'boots.json'):
            path = Path(folder) / name
            shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)
        config.save_config({**SAVED, **body})
        app.settings, app.runner = SettingsManager(), None
        app.screen.picture = app.screen.test = bridge._issues_at = None
        app.refresh()

    def told(body):
        """What reached the game."""
        return {'clicks': game.clicks, 'pressed': game.pressed, 'draft': game.draft}

    bridge.commands = lambda: {**ordinary(), 'told': told, 'game': bridge._command(change), 'reset': bridge._command(reset),
                               'incident': bridge._command(incident)}
    bridge.start(port)
    print(bridge.problem or bridge.url, flush=True)
    while True:
        app.pump()
        loop.run_due()
        time.sleep(0.02)


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 5197)

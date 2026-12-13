"""The web interface with the real BotRunner, but a simulated game: no key is sent and nothing is captured.

    python -m tests.fake_bot [port]

Used by web/e2e/live.spec.ts, and to try the page by hand without Tibia.
"""

from copy import deepcopy
import queue
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock

from src import incidents, screen_reader
from src.game_context import GameContext
from src.managers.bot_runner import FEATURES, BotRunner
from src.managers.settings_manager import DEFAULTS
from src.web_bridge import WebBridge

REGION = {'left': 1, 'top': 2, 'width': 20, 'height': 12}


class FakeGame:
    """Mana and soul that come back quickly, and a rune spell that uses them."""

    def __init__(self):
        self.mana, self.soul, self.focused = 700.0, 112, True
        self.refuses = False

    def cast(self, key):
        cost, soul = (985, 5) if key == 'F11' else (440, 0)
        if not self.refuses and self.mana >= cost and self.soul >= soul:
            self.mana, self.soul = self.mana - cost, self.soul - soul

    def read(self, region, font):
        return int({'mana': self.mana, 'soul': self.soul}[font]), 'read', 1


class FakeWindow:
    """The parts of MiniBotGUI that WebBridge uses, with one thread in Tk's place."""

    def __init__(self):
        self.game = FakeGame()
        screen_reader.read_region = self.game.read
        self.runtime_settings = {**deepcopy(DEFAULTS), 'rune_enabled': True, 'rune_key': 'F11', 'rune_mana_enabled': True,
                                 'rune_mana_cost': 985, 'rune_fallback_key': 'F12', 'rune_fallback_mana_cost': 440,
                                 'rune_soul_enabled': True, 'rune_soul_minimum': 5, 'rune_soul_mode': 'alternate',
                                 'soul_region': REGION, 'mana_region': REGION, 'logout_timer_minutes': 245, 'timer_enabled': True,
                                 'food_enabled': True, 'foods': [{'key': 'F9', 'region': None}]}
        self.variables = {f'{feature}_enabled': SimpleNamespace(set=lambda on, feature=feature: self.runtime_settings.update(
            {f'{feature}_enabled': on})) for feature in FEATURES}
        self._runner, self._worker, self._start_job, self._countdown_left = None, None, None, 0
        self._start_refused, self._live_status, self.bot_running = None, {}, False
        self._stop = threading.Event()
        self._calls = queue.Queue()

    def _post(self, callback, *args):
        self._calls.put((callback, args))

    def log(self, text):
        print(text, flush=True)

    def flush_settings(self):
        return True

    def start_issues(self):
        return [] if any(self.runtime_settings[f'{f}_enabled'] for f in FEATURES) else ['Enable at least one feature before starting']

    def feature_status(self, feature):
        if self.bot_running and self.runtime_settings[f'{feature}_enabled']:
            return self._live_status.get(feature, 'Waiting for first action'), not self._live_status.get(f'{feature}_paused')
        return 'Configured', True

    def start_bot(self):
        self._start_refused = '; '.join(self.start_issues()) or None
        if not self._start_refused and not self.bot_running:
            self._start_job, self._countdown_left, self._starts_at = 'job', 5, time.monotonic() + 5

    def stop_bot(self):
        self._start_job = None
        if self.bot_running:
            self._runner.record.end_by_user(self._runner)
        self._stop.set()
        self.bot_running = False

    def retry_spells(self):
        self._runner.retry_spells.set()

    def _launch(self):
        self._start_job, self._live_status = None, {}
        self._stop = threading.Event()
        controls = SimpleNamespace(press=lambda key: None)
        features = SimpleNamespace(make_rune=self.game.cast, eat_food=lambda key: None, timed_logout=lambda: True,
                                   random_interval=lambda low, high: low * 60, controls=controls, drag_item=Mock())
        rings = Mock(status='Ring off', paused=False, attempts=0, last_match=None, last_capture_at=None, empty_frames=0, next_equip=0)
        rings.run_cycle.return_value = False
        self._runner = BotRunner(features, rings, lambda: self.runtime_settings, lambda: set(FEATURES), self._stop, self.log,
                                 get_context=lambda: GameContext(observed_at=time.monotonic() - 0.05, focused=self.game.focused,
                                                                 input_monitoring=True, chat_ready=True, turn_ready=True))
        self.bot_running = True

    def run(self):
        next_tick = 0
        while True:
            try:
                callback, args = self._calls.get(timeout=0.05)
                callback(*args)
            except queue.Empty:
                pass
            now = time.monotonic()
            if self._start_job:
                self._countdown_left = max(1, round(self._starts_at - now))
                if now >= self._starts_at:
                    self._launch()
            if self.bot_running and now >= next_tick:
                next_tick = now + 0.1
                self.game.mana = min(2310, self.game.mana + 8)   # faster, and no two readings agree
                self._runner.tick()
                self._live_status = self._runner.status_snapshot()
                self.bot_running = not self._stop.is_set()


def main(port):
    incidents.report = lambda *args, **kwargs: None
    window = FakeWindow()
    bridge = WebBridge(window, to_front=lambda: setattr(window.game, 'focused', True))
    bridge.start(port)
    commands = bridge.server.commands
    # Only here: let a test change the simulated game.
    commands['game'] = lambda body: [setattr(window.game, name, value) for name, value in body.items()] and bridge.state()
    commands['settings'] = lambda body: window.runtime_settings.update(body) or bridge.state()
    print(bridge.url, flush=True)
    window.run()


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 5197)

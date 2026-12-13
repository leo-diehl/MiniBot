"""Replay a rune cycle with regenerating mana through the real scheduler (no key presses)."""
import threading
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.managers.bot_runner import BotRunner, FEATURES
from src.managers.settings_manager import DEFAULTS
from src.routine import carry_over


def replay(seconds=60):
    values = dict(DEFAULTS, rune_enabled=True, rune_key='F11', rune_mana_enabled=True, rune_mana_cost=530,
                  mana_region={'left': 1, 'top': 1, 'width': 36, 'height': 11})
    clock = [0.0]
    state = {'mana': 600.0}
    features = SimpleNamespace(eat_food=Mock(), auto_tab=Mock(),
                               timed_logout=Mock(),
                               random_interval=lambda a, b: a)
    features.make_rune = Mock(side_effect=lambda key: state.__setitem__('mana', state['mana'] - 530))
    log = []
    values['routine'] = carry_over(values)
    runner = BotRunner(features, Mock(paused=False), lambda: values, lambda: set(FEATURES), threading.Event(),
                       log.append, clock=lambda: clock[0])
    # Tibia regenerates mana in small steps; ~16 per second here.
    with patch('src.managers.bot_runner.screen_reader.read_region',
               side_effect=lambda region, font: (int(state['mana']), 'ok', 3)):
        while clock[0] < seconds:
            runner.tick()
            clock[0] += 0.05
            state['mana'] = min(1530, state['mana'] + 16 * 0.05)
    return features.make_rune.call_count, runner.casts.paused, log


if __name__ == "__main__":
    casts, fault, log = replay()
    print(f"casts in 60s: {casts}, paused: {fault}")
    print("\n".join(log))

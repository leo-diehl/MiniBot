"""Blocks combine: BotRunner knows how to run one, not which ones there are."""

from unittest.mock import Mock, patch

from src.blocks.base import DoWhen, Keep
from src.sensors import Condition
from tests.test_bot_runner import enable_mana, session  # noqa: F401  (fixture)


class Potion(DoWhen):
    """Nothing in the bot knows this one."""
    name = 'potion'
    when = Condition('mana', '<', 200)

    def keys(self, values):
        return ['f3']

    def numbers(self, values):
        return {'mana'}

    def every(self, values):
        return None

    def look(self, values, now):
        self.bot.look_at('mana', values, now)

    def conditions_hold(self, now):
        return bool(self.when.check(self.bot.readings(now)))

    def do(self, values):
        self.bot.features.controls.press('f3')
        self.bot.sent(self.name)

    def status(self, values, now):
        return {'potion': 'Drinks below 200 mana'}


class Amulet(Keep):
    name = 'amulet'
    worn = False

    def keys(self, values):
        return ['f4']

    def coming(self, values, now):
        return not self.worn

    def act(self, values, now):
        if self.worn:
            return False
        self.worn = True
        self.bot.features.controls.press('f4')
        return True


def add(s, block):
    s.features.controls = Mock(press=s.events.append)
    s.values[f'{block.name}_enabled'] = True
    ready = s.runner.get_ready()
    s.runner.get_ready = lambda: ready | {block.name}
    s.runner.blocks += (block,)
    return block


def test_a_new_block_acts_shares_the_mana_reading_and_shows_its_status(session):  # noqa: F811
    s = session
    add(s, Potion(s.runner))
    mana = [500]
    with patch('src.screen_reader.read_region', side_effect=lambda *a: (mana[0], 'ok', 3)):
        s.values['mana_region'] = {'left': 1, 'top': 1, 'width': 36, 'height': 11}
        s.runner.tick()
        assert s.events == []
        mana[0] = 150
        s.clock[0] += 1
        s.runner.tick()
        assert s.events == ['f3']
    assert s.runner.status_snapshot()['potion'] == 'Drinks below 200 mana'
    s.runner.guard_game_focus, s.runner.get_context = True, lambda: None
    assert 'Waiting for' in s.runner.status_snapshot()['potion']


def test_a_spell_waits_for_whatever_it_is_told_to_go_after(session):  # noqa: F811
    s = session
    s.values['rune_enabled'] = True
    add(s, Amulet(s.runner))
    s.runner.casting.after += ('amulet',)
    s.runner.tick()
    assert s.events == ['f4']
    s.runner.tick()
    assert s.events == ['f4', 'rune']


def test_a_block_that_fails_does_not_stop_the_others(session):  # noqa: F811
    s = session
    s.values['food_enabled'] = True
    potion = add(s, Potion(s.runner))
    potion.conditions_hold = lambda now: True
    potion.do = lambda values: 1 / 0
    s.runner.tick()
    s.runner.tick()
    assert s.events == ['food'] and 'division' in s.runner.errors['potion']


def test_switching_casting_off_and_on_forgives_refused_casts(session):  # noqa: F811
    s = session
    enable_mana(s, cost=530)
    with patch('src.screen_reader.read_region', return_value=(1530, 'match', 4)):
        s.runner.tick()
        for _ in range(2):
            s.runner.casting.casts.fail(s.clock[0])
        s.values['rune_enabled'] = False
        s.runner.tick()
        s.values['rune_enabled'] = True
        s.runner.tick()
    assert s.runner.casting.casts.rounds == 0 and not s.runner.casting.casts.paused

"""Low soul: boots and ring come off, and the boots go back on before runes resume."""

from unittest.mock import patch

import numpy as np
import pytest
from PIL import Image

from src import boots_swap
from src.auto_boots import BootsWatch
from src.auto_rings import RingBot
from src.boots_swap import BootsSwap, slot_empty
from tests.test_boots_swap import GREYED, SPARE, window
from tests.test_bot_runner import session  # noqa: F401 (fixture)

BOOTS, RING = {'left': 1598, 'top': 260, 'width': 32, 'height': 32}, {'left': 1561, 'top': 238, 'width': 32, 'height': 32}
BOOTS_SLOT, RING_SLOT, BACKPACK = (1614, 276), (1577, 254), (1651, 183)
WORN = Image.new('RGB', (64, 64), (120, 60, 200))


def empty_slot():
    pixels = np.full((32, 32, 3), 40, np.uint8)
    pixels[4:28, 4:28] = boots_swap._load('empty_boots_slot.png')
    return Image.fromarray(pixels)


def test_an_empty_slot_is_recognised_at_both_scales():
    region = (1598, 260, 32, 32)
    assert slot_empty(empty_slot(), region)
    assert slot_empty(empty_slot().resize((64, 64), Image.Resampling.NEAREST), region)
    assert not slot_empty(WORN, region)
    assert not slot_empty(empty_slot().crop((0, 0, 10, 10)), (1598, 260, 10, 10))   # area too small to tell


@pytest.fixture
def resting(session):  # noqa: F811
    """A small world: drags move the boots and the ring; s.slot is 'charged', 'worn' or 'empty'."""
    s = session
    s.slot, s.soul, s.packed, s.stuck = 'charged', 150, 0, False
    pictures = {'charged': Image.fromarray(np.random.default_rng(2).integers(0, 255, (32, 32, 3), dtype=np.uint8)),
                'worn': WORN, 'empty': empty_slot()}
    s.values.update(rune_enabled=True, rune_soul_enabled=True, rune_soul_mode='wait', rune_soul_minimum=5,
                    rune_soul_resume=100, rune_soul_rest_enabled=True, rune_interval=20, soul_region=BOOTS,
                    boots_enabled=True, boots_swap_enabled=True, boots_region=BOOTS, boots_soul_wait_enabled=False)
    s.runner.boots = BootsWatch(capture=lambda region: pictures[s.slot], load=lambda region: WORN)
    s.runner.boots_swap = BootsSwap(capture=lambda: window((SPARE, 100, 50)) if s.packed else window((GREYED, 10, 200)))

    def drag(start, end):
        s.events.append((start, end))
        if s.stuck:
            return
        if (start, end) == (BOOTS_SLOT, BACKPACK):
            s.slot, s.packed = 'empty', s.packed + 1
        elif end == BOOTS_SLOT:
            s.slot, s.packed = 'charged', s.packed - 1

    s.features.drag_item = drag

    def run(seconds):
        for _ in range(int(seconds * 2)):
            s.clock[0] += .5
            s.runner.tick()

    s.run = run
    with patch('src.managers.bot_runner.screen_reader.read_region', side_effect=lambda *a: (s.soul, 'ok', 1)):
        yield s


def test_boots_rest_until_soul_is_back_and_go_on_before_the_next_rune(resting):
    s = resting
    s.run(30)
    assert set(s.events) == {'rune'}
    s.soul = 4
    s.events.clear()
    s.run(60)
    assert s.events == [(BOOTS_SLOT, BACKPACK)] and s.slot == 'empty'
    assert s.runner.status_snapshot()['boots'] == 'Soft boots off: Low soul'
    s.soul = 99
    s.run(600)
    assert s.events == [(BOOTS_SLOT, BACKPACK)]         # 99 is not enough, and nothing puts the boots on early
    s.soul = 100
    s.events.clear()
    s.run(30)
    assert s.events[0] == ((117, 67), BOOTS_SLOT) and s.events[1] == 'rune'
    assert s.slot == 'charged' and not s.stop.is_set()


def test_without_the_option_the_boots_stay_on(resting):
    s = resting
    s.values['rune_soul_rest_enabled'] = False
    s.soul = 4
    s.run(120)
    assert s.events == []


def test_boots_that_do_not_come_off_are_tried_three_times(resting):
    s = resting
    s.soul, s.stuck = 4, True
    s.run(300)
    assert s.events == [(BOOTS_SLOT, BACKPACK)] * 3 and not s.stop.is_set()
    assert 'Could not take' in s.runner.status_snapshot()['boots']


def test_starting_with_the_boots_off_puts_them_on_first(resting):
    """The bot was stopped while resting."""
    s = resting
    s.slot, s.packed = 'empty', 1
    s.run(30)
    assert ((117, 67), BOOTS_SLOT) in s.events and s.slot == 'charged'


def test_no_boots_to_put_back_on_ends_the_session(resting):
    s = resting
    s.soul = 4
    s.run(30)
    s.packed, s.soul = 0, 100
    s.events.clear()
    s.run(30)
    assert s.stop.is_set() and 'rune' not in s.events


def test_worn_out_boots_are_not_replaced_while_resting(resting):
    s = resting
    s.soul, s.slot, s.packed = 4, 'worn', 1
    s.run(60)
    assert s.events == [] and not s.stop.is_set()
    s.soul = 100
    s.run(40)
    assert s.slot == 'charged'


def test_nothing_is_taken_off_while_tibia_is_not_in_front(resting):
    s = resting
    s.soul = 4
    with patch.object(s.runner, 'game_wait_reason', return_value='Waiting for Tibia to be focused'):
        s.run(60)
    assert s.events == []


def test_the_ring_is_dragged_off_without_an_unequip_hotkey(resting):
    s = resting
    taught, on = Image.new('RGB', (64, 64), (30, 30, 30)), Image.new('RGB', (64, 64), (200, 80, 60))
    s.runner.rings = RingBot(controls=None)         # any key press would fail
    s.values.update(ring_enabled=True, ring_region=RING, ring_unequip_key='', rune_soul_rest_enabled=True)
    s.soul = 4

    def view(region):
        return taught if (RING_SLOT, BACKPACK) in s.events else on

    with patch('src.auto_rings.load_empty_slot', return_value=taught), \
         patch('src.auto_rings.screen_reader.capture_region', side_effect=view):
        s.run(60)
    assert sorted(s.events) == sorted([(BOOTS_SLOT, BACKPACK), (RING_SLOT, BACKPACK)])


def test_the_ring_goes_back_on_before_the_first_rune_after_resting(resting):
    """2026-12-09 17:18: soul back to 100, boots on, but the ring waited for a rune cast first."""
    s = resting
    taught, on = Image.new('RGB', (64, 64), (30, 30, 30)), Image.new('RGB', (64, 64), (200, 80, 60))
    s.ring_on = True

    class Keys:
        def press(self, key):
            s.events.append(key)
            s.ring_on = True

    s.runner.rings = RingBot(controls=Keys())
    s.values.update(ring_enabled=True, ring_region=RING, ring_key='f8', ring_unequip_key='', ring_stall_minutes=4)

    def drag(start, end, boots=s.features.drag_item):
        if (start, end) == (RING_SLOT, BACKPACK):
            s.events.append((start, end))
            s.ring_on = False
        else:
            boots(start, end)

    s.features.drag_item = drag
    with patch('src.auto_rings.load_empty_slot', return_value=taught), \
         patch('src.auto_rings.screen_reader.capture_region', side_effect=lambda region: on if s.ring_on else taught):
        s.soul = 4
        s.run(600)                                      # resting longer than the stall time
        assert not s.ring_on
        s.soul = 100
        s.events.clear()
        s.run(60)
    assert 'f8' in s.events and 'rune' in s.events
    assert s.events.index('f8') < s.events.index('rune')

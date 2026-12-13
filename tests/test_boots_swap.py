"""Finding a spare pair of soft boots, putting it on, and noticing that none is left."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pytest
from PIL import Image

from src import boots_swap, game_mouse
from src.boots_swap import BootsSwap, find_spare, in_points, none_left
from src.flow_settings import setup_issues
from src.managers.settings_manager import DEFAULTS
from src.routine import flow_from_cards
from tests.test_bot_runner import boots_session, session  # noqa: F401 (fixture)

SPARE, GREYED = 'soft_boots_spare.png', 'soft_boots_none_1.png'


def window(*pictures):
    """A 400x300 game window with these pictures at (x, y)."""
    pixels = np.random.default_rng(1).integers(60, 80, (300, 400, 3), dtype=np.uint8)
    for name, x, y in pictures:
        picture = boots_swap._load(name)
        pixels[y:y + picture.shape[0], x:x + picture.shape[1]] = picture
    return pixels


def test_pictures_are_found_where_they_are():
    assert find_spare(window((SPARE, 100, 50))) == (117, 67)
    assert find_spare(window((GREYED, 100, 50))) is None
    assert none_left(window((GREYED, 10, 200))) and none_left(window(('soft_boots_none_2.png', 10, 200)))
    assert not none_left(window((SPARE, 100, 50)))


def test_the_first_of_several_pairs_is_taken():
    """The pair that was taken off is at the front: use it up before starting the next."""
    assert find_spare(window((SPARE, 137, 50), (SPARE, 100, 50), (SPARE, 63, 87))) == (117, 67)


def test_a_retina_capture_is_searched_in_points():
    image = Image.fromarray(window((SPARE, 100, 50)))
    retina = image.resize((800, 600), Image.Resampling.NEAREST)
    assert find_spare(in_points(retina, 2)) == (117, 67)


@pytest.fixture
def swapping(session):  # noqa: F811
    """Worn boots; s.view[0] is what the game window shows; a drag puts the spare on if s.works."""
    worn = [True]
    s = boots_session(session, worn)
    s.worn, s.view, s.works = worn, [window()], True
    s.values.update(boots_swap_enabled=True, boots_soul_wait_enabled=False)
    s.runner.boots_swap = BootsSwap(capture=lambda: s.view[0])

    def drag(start, end):
        s.events.append(('drag', start, end))
        worn[0] = not s.works

    s.features.drag_item = drag

    def run(seconds):
        for _ in range(int(seconds)):
            s.clock[0] += 1
            s.runner.tick()

    s.run = run
    return s


def test_a_spare_pair_goes_on_and_the_session_continues(swapping):
    s = swapping
    s.view[0] = window((SPARE, 100, 50))
    s.run(60)
    assert s.events == [('drag', (117, 67), (1614, 276))]
    assert not s.stop.is_set()
    assert s.runner._readings(s.clock[0])['boots_out'] is False
    assert any('new pair is on' in call.args[0] for call in s.runner.write_log.call_args_list)


def test_the_second_spare_gets_its_own_tries(swapping):
    s = swapping
    s.view[0] = window((SPARE, 100, 50))
    s.run(60)
    s.worn[0] = True
    s.run(60)
    assert len(s.events) == 2 and s.runner.boots_swap.attempts == 0 and not s.stop.is_set()


def test_no_pair_left_ends_the_session_soon(swapping):
    s = swapping
    s.view[0] = window((GREYED, 10, 200))
    s.run(14)
    assert not s.stop.is_set()          # worn out after 11 s; the button needs a second look
    s.run(6)
    assert s.stop.is_set() and s.events == []
    assert s.runner.boots_swap.reason == 'no charged pair left'


def test_a_spare_in_a_trunk_is_not_dragged(swapping):
    """The game refuses that swap; the greyed-out button says the pair is not on you."""
    s = swapping
    s.view[0] = window((SPARE, 100, 50), (GREYED, 10, 200))
    s.run(20)
    assert s.stop.is_set() and s.events == []
    assert s.runner.boots_swap.reason == 'the only charged pair is not in your backpack'


def test_a_spare_in_a_closed_backpack_gets_a_minute(swapping):
    s = swapping
    s.run(50)
    assert not s.stop.is_set() and 'open the backpack' in s.runner.status_snapshot()['boots']
    s.view[0] = window((SPARE, 100, 50))
    s.run(30)
    assert len(s.events) == 1 and not s.stop.is_set()


def test_no_spare_in_sight_for_a_minute_ends_the_session(swapping):
    swapping.run(80)
    assert swapping.stop.is_set() and swapping.events == []


def test_a_window_that_cannot_be_captured_does_not_keep_the_session_open(swapping):
    swapping.runner.boots_swap.capture = Mock(side_effect=RuntimeError('no window'))
    swapping.run(80)
    assert swapping.stop.is_set()


def test_a_spare_that_never_goes_on_is_tried_three_times(swapping):
    s = swapping
    s.works, s.view[0] = False, window((SPARE, 100, 50))
    s.run(120)
    assert len(s.events) == 3 and s.stop.is_set()


def test_nothing_is_dragged_while_tibia_is_not_in_front(swapping):
    s = swapping
    s.view[0] = window((SPARE, 100, 50))
    with patch.object(s.runner, 'game_wait_reason', return_value='Waiting for Tibia to be focused'):
        s.run(120)
    assert s.events == [] and not s.stop.is_set()
    s.run(10)
    assert len(s.events) == 1


def test_the_spare_is_located_again_right_before_the_drag():
    """A new rune shifts the items in the backpack."""
    views = iter([window((SPARE, 100, 50)), window((SPARE, 137, 50))])
    swap, drag = BootsSwap(capture=lambda: next(views)), Mock()
    swap.look(0)
    assert swap.ready and swap.swap((5, 5), drag, 0)
    drag.assert_called_once_with((154, 67), (5, 5))


def test_cards_wait_for_the_last_pair_only_when_swapping():
    values = dict(DEFAULTS, boots_soul_wait_enabled=False, rune_interval=60, rune_key='f5')
    for swap, sensor in ((True, 'boots_out'), (False, 'boots_worn')):
        flow = flow_from_cards({**values, 'boots_swap_enabled': swap}, {'boots'})
        assert flow.transitions[0].when[0].sensor == sensor


def test_a_custom_flow_about_spares_needs_the_option():
    from src.flow import to_dict
    values = dict(DEFAULTS, boots_soul_wait_enabled=False, rune_interval=60, rune_key='f5', boots_enabled=True,
                  rune_enabled=True, boots_swap_enabled=True)
    values['flow'] = to_dict(flow_from_cards(values, {'boots'}))
    assert setup_issues(values) == []
    assert 'spare pair' in setup_issues({**values, 'boots_swap_enabled': False})[0]


class FakeQuartz:
    kCGHIDEventTap = kCGMouseButtonLeft = 0
    kCGEventMouseMoved, kCGEventLeftMouseDown, kCGEventLeftMouseDragged, kCGEventLeftMouseUp = 'move', 'down', 'drag', 'up'

    def __init__(self):
        self.sent = []

    def CGEventCreateMouseEvent(self, source, kind, point, button):
        return kind, point

    def CGEventPost(self, tap, event):
        self.sent.append(event)

    def CGEventCreate(self, source):
        return None

    def CGEventGetLocation(self, event):
        return SimpleNamespace(x=7, y=8)


def test_a_drag_ends_on_the_slot_and_gives_the_pointer_back():
    q = FakeQuartz()
    with patch('src.game_mouse.pyautogui.failSafeCheck'):
        game_mouse.drag((10, 10), (50, 90), native=q, sleep=lambda seconds: None)
    assert q.sent[1] == ('down', (10, 10))
    assert q.sent[-2:] == [('up', (50, 90)), ('move', (7, 8))]


def test_an_interrupted_drag_drops_the_item_where_it_was():
    q, naps = FakeQuartz(), iter([None] * 8)

    def sleep(seconds):
        try:
            next(naps)
        except StopIteration:
            raise RuntimeError('interrupted')

    with patch('src.game_mouse.pyautogui.failSafeCheck'), pytest.raises(RuntimeError):
        game_mouse.drag((10, 10), (50, 90), native=q, sleep=sleep)
    assert q.sent[-1] == ('up', (10, 10))

"""Reading the open containers, choosing moves, and a whole restock in a simulated game."""

from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from PIL import Image

from src import containers, restock
from src.containers import Container, Slot, find_containers, same_title
from src.flow import problems
from src.flow_settings import setup_issues
from src.routine import flow_from_cards
from src.restock import Done, Failed, Move, Restock, View, load_roles, next_move, role_of, save_role, view_of
from tests.test_bot_runner import session  # noqa: F401 (fixture)
from tests.test_flow import cards

FIXTURES = Path(__file__).parent / 'fixtures'
SD, BLANK = 'sudden_death', 'blank'


def picture(name):
    return np.asarray(Image.open(FIXTURES / name).convert('RGB'))


def held(container):
    return [(slot.item, slot.count) for slot in container.slots if slot.item]


# --- reading real captures (2026-12-10 and 12)

def test_open_containers_and_their_stacks_are_read():
    golden, supply, main, bag = find_containers(picture('containers_open.png'))
    assert held(golden) == []
    assert held(supply) == [(BLANK, 12), (BLANK, 100)]
    assert [item for item, _ in held(main)] == ['other'] * 6
    assert held(bag) == [(SD, 24)] + [(SD, 100)] * 3 + [(BLANK, 42)] + [(BLANK, 100)] * 3
    assert (bag.total(SD), bag.total(BLANK), len(bag.slots), bag.complete) == (324, 342, 20, True)


def test_containers_are_recognised_by_their_header():
    before, after = (find_containers(picture(name)) for name in ('containers_open.png', 'containers_after_deposit.png'))
    for i, a in enumerate(before):
        assert [same_title(a.title, b.title) for b in after] == [i == j for j in range(4)]   # both Brocades too


def test_a_panel_that_is_cut_off_does_not_prove_there_are_no_blanks():
    bag = find_containers(picture('containers_cut_off.png'))[-1]
    assert held(bag)[0] == (SD, 16) and not bag.complete
    assert bag.total(BLANK) is None and bag.total(SD) is None


def test_nothing_is_found_without_containers():
    assert find_containers(np.random.default_rng(3).integers(0, 255, (400, 400, 3), dtype=np.uint8)) == []


def test_roles_are_remembered_by_header(tmp_path):
    golden, supply, main, bag = (c.title for c in find_containers(picture('containers_open.png')))
    save_role(bag, 'work', tmp_path)
    save_role(golden, 'deposit', tmp_path)
    save_role(main, 'deposit', tmp_path)
    save_role(supply, 'supply', tmp_path)
    roles = load_roles(tmp_path)
    assert [role_of(t, roles) for t in (golden, supply, main, bag)] == ['deposit', 'supply', 'deposit', 'work']
    save_role(main, 'work', tmp_path)                   # one work bag: the old one loses its role
    save_role(golden, None, tmp_path)
    roles = load_roles(tmp_path)
    assert [role_of(t, roles) for t in (golden, supply, main, bag)] == [None, 'supply', 'work', None]


# --- choosing

def bag(*stacks, slots=20, title=None):
    stacks = list(stacks) + [(None, None)] * (slots - len(stacks))
    return Container(title, tuple(Slot((i, 0), item, count) for i, (item, count) in enumerate(stacks)))


def choose(work, deposit=bag(), supply=bag((BLANK, 100)), capacity=0):
    return next_move(View(work, (deposit,), (supply,), capacity))


def test_full_stacks_are_deposited_first():
    move = choose(bag((SD, 27), (SD, 100)), capacity=500)
    assert (move.item, move.count, move.start) == (SD, 100, (1, 0)) and round(move.ounces) == 70


def test_the_rest_goes_too_when_no_blanks_would_fit_otherwise():
    """Live on 2026-12-12: 205 oz free, a stack of blanks weighs 210, the 27 finished runes made the difference."""
    assert choose(bag((SD, 27), (BLANK, 53)), capacity=205).item == SD
    assert choose(bag((SD, 27), (BLANK, 53)), capacity=224).item == BLANK
    assert isinstance(choose(bag((SD, 27), (BLANK, 53)), capacity=20), Done)     # would not help: keep them
    assert choose(bag((SD, 27)), capacity=20).item == SD                        # nothing to cast with: any quantity


def test_the_biggest_stack_that_fits_is_pulled_onto_one_it_fits_into():
    supply = bag((BLANK, 12), (BLANK, 40), (BLANK, 100))
    move = choose(bag((BLANK, 53)), supply=supply, capacity=100)
    assert (move.count, move.start, move.end) == (40, (1, 0), (0, 0))
    move = choose(bag((BLANK, 90)), supply=supply, capacity=100)
    assert move.end == (1, 0)                           # 40 do not fit on 90: an empty slot


def test_room_is_left_for_the_runes_the_blanks_become():
    assert isinstance(choose(bag((BLANK, 100), slots=8), supply=bag((BLANK, 100)), capacity=900), Move)     # 6 stacks
    assert isinstance(choose(bag((BLANK, 100), (BLANK, 100), slots=8), capacity=900), Done)                 # 9 stacks


@pytest.mark.parametrize('view, reason', [
    (View(None, (bag(),), (bag(),), 9), 'work bag is not in sight'),
    (View(bag((SD, None)), (bag(),), (bag(),), 9), 'cannot be read'),
    (View(bag((SD, 100)), (), (bag(),), 9), 'deposit is not in sight'),
    (View(bag((SD, 100)), (bag(*[('other', None)] * 20),), (bag(),), 9), 'deposit is full'),
    (View(bag(), (bag(),), (), 9), 'supply is not in sight'),
    (View(bag(), (bag(),), (bag(),), 9), 'supply is empty'),
    (View(bag(), (bag(),), (bag((BLANK, 100)),), None), 'capacity cannot be read'),
    (View(bag(), (bag(),), (bag((BLANK, 100)),), 209), 'fits in the free capacity'),
])
def test_what_stops_a_restock_and_why(view, reason):
    result = next_move(view)
    assert isinstance(result, Failed) and reason in result.reason


def test_blanks_in_the_bag_are_enough_to_go_on():
    assert isinstance(choose(bag((BLANK, 5)), supply=bag(), capacity=900), Done)


def test_a_second_deposit_is_used_when_the_first_is_full():
    full, spare = bag(*[('other', None)] * 20), bag()
    assert next_move(View(bag((SD, 100)), (full, spare), (), 0)).end == spare.free


# --- a simulated game

TITLES = {name: find_containers(picture('containers_open.png'))[i].title for i, name in enumerate(('deposit', 'supply', 'main', 'work'))}
AT = {'deposit': (160, 20), 'supply': (160, 240), 'work': (340, 240)}


class Game:
    """Draws containers like Tibia and follows its rules, as seen live."""

    def __init__(self, capacity=20, **bags):
        self.bags = {name: list(bags.get(name, [])) for name in AT}
        self.capacity, self.drags, self.closed, self.stuck, self.carried = capacity, [], set(), False, False

    def picture(self):
        pixels = np.full((460, 400, 3), 70, np.uint8)
        for name, (x, y) in AT.items():
            if name in self.closed:
                continue
            tx, ty, width, height = containers.TITLE
            pixels[y + ty:y + ty + height, x + tx:x + tx + width] = TITLES[name]
            buttons = containers._picture('container_buttons.png')
            pixels[y:y + buttons.shape[0], x:x + buttons.shape[1]] = buttons
            for i in range(20):
                left, top = x - 138 + i % 4 * 37, y + 20 + i // 4 * 37
                pixels[top - 1:top + 33, left - 1:left + 33] = 100
                pixels[top - 1, left:left + 32] = 30
                slot = pixels[top:top + 32, left:left + 32]
                slot[:] = containers._picture('container_empty_slot.png')
                if i < len(self.bags[name]):
                    item, count = self.bags[name][i]
                    slot[:] = 60
                    if item in containers.ITEMS:
                        icon = containers._picture(containers.ITEMS[item])
                        slot[2:2 + icon.shape[0], 5:5 + icon.shape[1]] = icon
                        for place, digit in enumerate(reversed(str(count))):
                            cell = containers._digits()[int(digit)][..., None]
                            slot[21:29, 24 - 8 * place:31 - 8 * place] = cell
        return pixels

    def capture(self, region=None):
        return self.picture(), int(self.capacity)

    def _slot(self, point):
        for name, (x, y) in AT.items():
            column, row = (point[0] - (x - 138)) / 37, (point[1] - (y + 20)) / 37
            if 0 <= column < 4 and 0 <= row < 5:
                return name, int(row) * 4 + int(column)
        raise AssertionError(f'dragged to the floor: {point}')

    def drag(self, start, end):
        (source, i), (target, j) = self._slot(start), self._slot(end)
        assert not {source, target} & self.closed
        item, count = self.bags[source][i]
        self.drags.append((item, count, source, target))
        weight = count * restock.WEIGHT[item] * (1 if source == 'work' else -1)
        if self.stuck or self.capacity + weight < 0:
            return
        del self.bags[source][i]
        there = self.bags[target]
        if j < len(there):
            assert there[j][0] == item and there[j][1] + count <= 100
            there[j] = (item, there[j][1] + count)
        else:
            there.insert(0, (item, count))
        if not self.carried:
            self.capacity += weight


ROLES = {'work': [TITLES['work']], 'deposit': [TITLES['deposit']], 'supply': [TITLES['supply']]}


def run(game, seconds=60, log=lambda text: None):
    task, now = Restock(game.capture, lambda: ROLES), 0
    while task.result is None and now < seconds:
        task.step(None, game.drag, now, log)
        now += 0.25
    return task


def total(stacks, item):
    return sum(count for name, count in stacks if name == item)


def test_the_simulated_game_is_read_like_the_real_one():
    game = Game(work=[(SD, 27), (SD, 100), (BLANK, 53)], supply=[(BLANK, 100)], deposit=[(SD, 68)])
    view = view_of(game.picture(), ROLES, 5)
    assert held(view.work) == game.bags['work'] and held(view.supplies[0]) == game.bags['supply']
    assert held(view.deposits[0]) == game.bags['deposit'] and (view.blanks, view.finished) == (53, 127)


def test_a_whole_restock():
    """The sequence done by hand in the client on 2026-12-12."""
    game = Game(65, work=[(SD, 27), (SD, 100), (SD, 100), (BLANK, 53)], deposit=[(SD, 100)], supply=[(BLANK, 100)])
    task = run(game)
    assert isinstance(task.result, Done)
    assert [(item, count) for item, count, *_ in game.drags] == [(SD, 100), (SD, 100), (SD, 27), (BLANK, 100)]
    assert total(game.bags['work'], BLANK) == 153 and total(game.bags['deposit'], SD) == 327
    assert int(game.capacity) in (13, 14)


def test_an_empty_bag_is_filled_as_far_as_capacity_allows():
    game = Game(10, work=[(SD, 50)] + [(SD, 100)] * 13, supply=[(BLANK, 30)] + [(BLANK, 100)] * 9)
    task = run(game)
    assert isinstance(task.result, Done) and total(game.bags['work'], SD) == 50     # no room gained by these
    assert total(game.bags['work'], BLANK) == 430        # 920 oz free: four full stacks and the 30


def test_a_move_that_does_not_happen_is_tried_three_times():
    game = Game(work=[(SD, 100)], supply=[(BLANK, 100)])
    game.stuck = True
    task = run(game)
    assert isinstance(task.result, Failed) and '3 tries' in task.result.reason and len(game.drags) == 3


def test_a_deposit_you_carry_frees_nothing_and_is_noticed():
    game = Game(work=[(SD, 100), (SD, 100)], supply=[(BLANK, 100)])
    game.carried = True
    task = run(game)
    assert isinstance(task.result, Failed) and 'outside your inventory' in task.result.reason and len(game.drags) == 1


def test_a_closed_container_fails_without_dragging():
    game = Game(work=[(SD, 100)], supply=[(BLANK, 100)])
    game.closed.add('deposit')
    task = run(game)
    assert isinstance(task.result, Failed) and 'deposit is not in sight' in task.result.reason and game.drags == []


def test_a_panel_hidden_for_a_moment_does_not_end_the_restock():
    game = Game(300, supply=[(BLANK, 100)])
    game.closed.add('supply')
    task = Restock(game.capture, lambda: ROLES)
    task.step(None, game.drag, 0)
    game.closed.clear()
    for now in range(1, 10):
        task.step(None, game.drag, now)
    assert isinstance(task.result, Done) and total(game.bags['work'], BLANK) == 100


# --- the flow and the bot

ON = {'restock_enabled': True, 'capacity_region': {'left': 1, 'top': 2, 'width': 20, 'height': 12}}


def test_the_cards_flow_with_restocking_is_sound():
    flow = flow_from_cards(cards(rune_soul_enabled=True, **ON), {'rune', 'restock', 'boots', 'timer'})
    assert problems(flow) == []
    assert 'blanks' in flow.sensors('runemaking')
    without = flow_from_cards(cards(rune_enabled=False, **ON), {'restock'})
    assert without.phase('restocking') is None


def test_a_custom_flow_with_the_task_needs_the_switch():
    from src.flow import to_dict
    data = to_dict(flow_from_cards(cards(**ON), {'rune', 'restock'}))
    assert any('Rune restocking' in issue for issue in setup_issues(cards(flow_custom=True, flow_draft=data)))


@pytest.fixture
def playing(session):  # noqa: F811
    """The whole bot with the simulated game; casting turns a blank into three finished runes."""
    s = session
    s.game = Game(139, work=[(SD, 97), (BLANK, 2)], supply=[(BLANK, 100)])
    s.soul = 50
    s.values.update(cards(rune_key='f5', rune_fallback_key='f6', rune_interval=20, rune_fallback_interval=20, food_enabled=False, foods=[], **ON))
    s.values.update(ring_enabled=False)
    s.runner.restock = Restock(s.game.capture, lambda: ROLES)
    s.features.drag_item = lambda start, end: (s.events.append('drag'), s.game.drag(start, end))

    def cast(key):
        s.events.append(key)
        bag = s.game.bags['work']
        if key == 'f5' and total(bag, BLANK):
            finished, blanks = total(bag, SD) + 3, total(bag, BLANK) - 1
            stacks = lambda item, n: ([(item, n % 100)] if n % 100 else []) + [(item, 100)] * (n // 100)
            s.game.bags['work'] = stacks(SD, finished) + stacks(BLANK, blanks)

    s.features.make_rune = cast

    def run(seconds):
        for _ in range(int(seconds * 2)):
            s.clock[0] += .5
            s.runner.tick()

    s.run = run
    with patch('src.managers.bot_runner.screen_reader.read_region', side_effect=lambda *a: (s.soul, 'ok', 1)):
        yield s


def test_out_of_blanks_restocks_and_carries_on(playing):
    s = playing
    s.run(120)
    assert s.game.drags == [(SD, 100, 'work', 'deposit'), (SD, 3, 'work', 'deposit'), (BLANK, 100, 'supply', 'work')]
    assert total(s.game.bags['work'], BLANK) > 90 and s.runner.phase.id == 'runemaking'
    first, last = s.events.index('drag'), len(s.events) - 1 - s.events[::-1].index('drag')
    assert 'f5' not in s.events[first:last] and 'f5' in s.events[last:]
    assert 'Blanks' in s.runner.status_snapshot()['restock']


def test_an_empty_supply_casts_the_alternate_spell_then_logs_out(playing):
    s = playing
    s.game.bags['supply'] = []
    s.run(120)
    assert s.runner.phase.id == 'no_blanks' and 'f6' in s.events and not s.stop.is_set()
    assert 'supply is empty' in s.runner.status_snapshot()['restock']
    s.soul = 200
    s.run(10)
    assert s.stop.is_set()


def test_refilling_the_bag_by_hand_resumes_runes(playing):
    s = playing
    s.game.bags['supply'] = []
    s.run(120)
    s.game.bags['work'] = [(BLANK, 100)]
    s.run(15)
    assert s.runner.phase.id == 'runemaking'


def test_a_closed_work_bag_never_counts_as_out_of_blanks(playing):
    s = playing
    s.game.closed.add('work')
    s.run(120)
    assert s.runner.phase.id == 'runemaking' and 'drag' not in s.events
    assert 'not in sight' in s.runner.status_snapshot()['restock']


def test_nothing_is_dragged_while_tibia_is_not_in_front(playing):
    s = playing
    s.run(60)
    s.game.bags['work'] = []
    s.events.clear()
    with patch.object(s.runner, 'game_wait_reason', return_value='Waiting for Tibia to be focused'):
        s.run(60)
    assert 'drag' not in s.events

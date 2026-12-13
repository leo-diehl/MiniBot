"""The new routine: decides like the interface, and does what today's settings do."""

from copy import deepcopy
from itertools import product
import json
from pathlib import Path
from random import Random

import pytest

from src.flow import FlowEngine, FlowError, Spell, problems, to_dict
from src.managers.settings_manager import DEFAULTS
from src.routine import carry_over, check_flow, to_flow, with_blocks
from tests.cards import flow_from_cards

SHARED = json.loads((Path(__file__).parent / 'shared' / 'flows.json').read_text())
REGION = {'left': 1, 'top': 2, 'width': 20, 'height': 12}
FEATURES = {'rune', 'restock', 'boots', 'ring', 'food', 'listen'}


def named(cases):
    return [pytest.param(case, id=case['name']) for case in cases]


@pytest.mark.parametrize('case', named(SHARED['problems']))
def test_agrees_with_the_interface_on_what_can_run(case):
    assert (problems(to_flow(case)) == []) is case['ok']


@pytest.mark.parametrize('case', named(SHARED['runs']))
def test_takes_the_same_rules_as_the_interface(case):
    engine = FlowEngine(to_flow(case, FEATURES - set(case['off'])), 0)
    for step in case['steps']:
        engine.step(step['readings'], step['at'])
        assert engine.phase.id == step['phase'], step


# --- carrying today's settings over

def mine(**changes):
    """Set up as it is used today: runes at 985 mana, an alternate spell at 440, soul 5 to 100."""
    return {**deepcopy(DEFAULTS), 'rune_enabled': True, 'rune_key': 'F11', 'rune_mana_enabled': True, 'rune_mana_cost': 985,
            'rune_fallback_key': 'F12', 'rune_fallback_mana_cost': 440, 'rune_soul_enabled': True, 'rune_soul_minimum': 5,
            'rune_soul_mode': 'alternate', 'soul_region': REGION, 'logout_timer_minutes': 245, 'restock_enabled': True,
            'boots_enabled': True, 'bed_training_enabled': True, 'timer_sleep_enabled': True, **changes}


def test_the_two_spells_are_carried_over():
    assert carry_over(mine())['spells'] == [
        {'id': 'sd', 'name': 'Sudden death', 'hotkey': 'F11', 'mana': 985, 'every': None, 'soul': 5, 'makesRune': True},
        {'id': 'alternate', 'name': 'Alternate spell', 'hotkey': 'F12', 'mana': 440, 'every': None, 'soul': 0, 'makesRune': False}]


def test_each_phase_casts_what_it_casts_today():
    flow = to_flow(carry_over(mine()))
    assert flow.phase('runemaking').spell == Spell('F11', True, mana=985)
    assert {flow.phase(name).spell for name in ('low_soul', 'no_blanks', 'winding_down')} == {Spell('F12', False, mana=440)}
    # Decided on purpose: only the spell that uses soul waits while soul cannot be read.
    assert [phase.id for phase in flow.phases if phase.cast_needs] == ['runemaking']


def test_settings_that_are_off_stay_in_the_flow_to_switch_on_later():
    rules = {rule['mark']: rule for rule in carry_over(mine(timer_enabled=False, rune_soul_enabled=False))['flow']['rules']}
    assert rules['session_end']['off'] and rules['session_end']['when'][0]['value'] == 245
    assert rules['rest']['off']


def test_bed_and_sleep_belong_to_the_ending():
    assert carry_over(mine(timer_sleep_enabled=False))['flow']['phases'][-1]['blocks'] == [{'kind': 'end', 'bed': True}]


def test_a_phase_of_version_2_0_becomes_a_list_of_blocks():
    form = {'id': 'a', 'label': 'A', 'mark': 'start', 'spell': 'sd', 'ring': 'off', 'boots': 'on', 'paused': ['dance'], 'minStay': 60}
    flow = {'initial': 'a', 'rules': [], 'phases': [form, {**form, 'id': 'b', 'spell': None, 'ring': 'alone', 'job': 'restock'},
                                                    {**form, 'id': 'c', 'job': 'end', 'sleep': True, 'bed': False}]}
    new = with_blocks(flow)
    assert new['phases'][0] == {'id': 'a', 'label': 'A', 'mark': 'start', 'minStay': 60, 'blocks': [
        {'kind': 'cast', 'spell': 'sd'}, {'kind': 'ring', 'keep': 'off'}, {'kind': 'boots', 'keep': 'on'}, {'kind': 'food'}, {'kind': 'chat'}]}
    assert [block['kind'] for block in new['phases'][1]['blocks']] == ['restock', 'boots', 'food', 'chat']
    assert new['phases'][2]['blocks'] == [{'kind': 'end', 'sleep': True}]
    assert check_flow(new) is new and with_blocks(new) == new


def test_what_a_phase_has_no_block_for_does_not_happen_in_it():
    phase, = to_flow({'spells': [], 'flow': {'initial': 'a', 'rules': [], 'phases': [{'id': 'a', 'label': 'A', 'blocks': [{'kind': 'food'}]}]}}).phases
    assert phase.spell is None and phase.boots == 'alone' and phase.task is None and not phase.ends_session
    assert set(phase.paused) == {'ring', 'dance', 'chat'}


@pytest.mark.parametrize('blocks', [
    [{'kind': 'fish'}], [{}], ['food'], [{'kind': 'food'}, {'kind': 'food'}], [{'kind': 'ring', 'keep': 'sideways'}], [{'kind': 'ring'}],
    [{'kind': 'food', 'spell': 'sd'}], [{'kind': 'end', 'bed': 1}], [{'kind': 'end'}, {'kind': 'food'}]])
def test_blocks_that_make_no_sense_are_refused(blocks):
    with pytest.raises(FlowError):
        check_flow({'initial': 'a', 'rules': [], 'phases': [{'id': 'a', 'label': 'A', 'blocks': blocks}]})


def test_a_spell_that_is_not_finished_is_listed_but_not_cast():
    data = carry_over(mine(rune_fallback_mana_cost=None))
    assert len(data['spells']) == 2 and to_flow(data).phase('low_soul').spell is None
    assert len(carry_over(mine(rune_fallback_key=''))['spells']) == 1
    assert problems(to_flow(data)) == []


def readings(random):
    values = {'soul': random.choice([None, 0, 4, 5, 60, 99, 100, 150, 199, 200]), 'blanks': random.choice([None, 0, 1, 40]),
              'boots_worn': random.random() < .05, 'boots_out': random.random() < .05, 'restocked': random.random() < .4,
              'restock_failed': random.random() < .3, 'session_minutes': random.choice([1, 100, 244, 244, 245])}
    return {name: value for name, value in values.items() if random.random() < .9}


OPTIONS = {'rune_soul_enabled': (True, False), 'rune_soul_mode': ('alternate', 'wait'), 'rune_soul_rest_enabled': (True, False),
           'restock_enabled': (True, False), 'timer_enabled': (True, False), 'boots_enabled': (True, False),
           'boots_swap_enabled': (True, False), 'boots_soul_wait_enabled': (True, False)}


def test_leaving_out_what_is_off_changes_nothing():
    """The bot runs the trimmed flow and the interface shows the whole one: they must be in step all along."""
    seen = set()
    for number, choice in enumerate(product(*OPTIONS.values())):
        values = mine(**dict(zip(OPTIONS, choice)))
        if not values['rune_soul_enabled'] and number % 2:
            values['soul_region'] = None
        on = {'rune'} | {name for name in ('restock', 'boots') if values[f'{name}_enabled']}
        data = carry_over(values)
        assert problems(to_flow(data)) == [], values
        for seed in range(4):
            random = Random(f'{number} {seed}')
            whole, trimmed = FlowEngine(to_flow(data, on), 0), FlowEngine(flow_from_cards(values, on), 0)
            now = 0
            for _ in range(120):
                now += random.choice([1, 30, 300])
                read = {**readings(random), 'phase_minutes': (now - whole.entered_at) / 60}
                changes = [[(c.source.id, c.target.id, c.transition.incident) for c in engine.step(read, now)]
                           for engine in (whole, trimmed)]
                assert changes[0] == changes[1], (values, read)
                for name in ('id', 'spell', 'ring', 'boots', 'task', 'paused', 'ends_session'):
                    assert getattr(whole.phase, name) == getattr(trimmed.phase, name), (name, values)
                seen |= {change[:2] for change in changes[0]}
    # The comparison means nothing for a rule that never fired.
    used = {(t.source, t.target) for t in to_flow(carry_over(mine())).transitions if t.source != '*'}
    assert used <= seen


def test_switching_off_the_phase_the_bot_is_in_starts_the_routine_over():
    engine = FlowEngine(flow_from_cards(mine(), FEATURES), 0)
    engine.step({'blanks': 0}, 1)
    assert engine.phase.id == 'restocking'
    engine.replace(flow_from_cards(mine(restock_enabled=False), FEATURES - {'restock'}), 2)
    assert engine.phase.id == 'runemaking'


def test_without_runes_the_bot_does_not_rest_or_fetch_blanks():
    flow = flow_from_cards(mine(rune_enabled=False), {'restock', 'boots'})
    assert [(p.id, p.label) for p in flow.phases][0] == ('runemaking', 'Making runes')
    assert not {'low_soul', 'restocking'} & {p.id for p in flow.phases}


def test_a_random_time_between_casts_is_kept():
    values = mine(rune_mana_enabled=False, rune_interval=60, rune_interval_max=90)
    assert flow_from_cards(values, {'rune'}).phase('runemaking').spell == Spell('F11', True, interval=60, interval_max=90)
    assert flow_from_cards(mine(rune_interval_max=90), {'rune'}).phase('runemaking').spell == Spell('F11', True, mana=985)


def test_a_custom_flow_keeps_its_phases_rules_and_spells():
    cards = flow_from_cards(mine(), FEATURES)
    data = carry_over(mine(flow=to_dict(cards)))
    assert [spell['hotkey'] for spell in data['spells']] == ['F11', 'F12']
    new = to_flow(data)
    assert problems(new) == []
    for old, carried in zip(cards.phases, new.phases, strict=True):
        for name in ('id', 'label', 'spell', 'ring', 'boots', 'task', 'paused', 'ends_session'):
            assert getattr(old, name) == getattr(carried, name)
    assert [(t.source, t.target, t.when) for t in cards.transitions] == [(t.source, t.target, t.when) for t in new.transitions]

"""The flow decides from readings alone: no screen, no input, no clock of its own."""

from copy import deepcopy
import json

import pytest

from src.flow import (ANY, Condition, Flow, FlowEngine, FlowError, Phase, Spell, Transition, from_dict, problems,
                      to_dict)
from src.flow_settings import active_flow, flow_from_cards, setup_issues
from src.managers.settings_manager import DEFAULTS, validate_settings

REGION = {'left': 1, 'top': 2, 'width': 20, 'height': 12}
LOW, ENOUGH = Condition('soul', '<', 5), Condition('soul', '>=', 5)


def two_phases(*transitions, **second):
    return Flow('a', (Phase('a', 'A'), Phase('b', 'B', **second)),
                transitions or (Transition('a', 'b', (LOW,)), Transition('b', 'a', (ENOUGH,))))


def cards(**changes):
    return {**deepcopy(DEFAULTS), 'rune_enabled': True, 'rune_key': 'F11', 'rune_fallback_key': 'F12',
            'soul_region': REGION, **changes}


# --- conditions and the engine

@pytest.mark.parametrize('readings, expected', [
    ({'soul': 4}, True), ({'soul': 5}, False), ({'soul': None}, None), ({}, None)])
def test_unreadable_or_unread_is_unknown_never_low(readings, expected):
    assert LOW.check(readings) is expected


def test_unreadable_condition_needs_a_failed_read_not_a_missing_one():
    unreadable = Condition('soul', 'unreadable')
    assert unreadable.check({'soul': None}) is True
    assert unreadable.check({'soul': 3}) is False
    assert unreadable.check({}) is None


def test_engine_moves_there_and_back_and_says_why():
    engine = FlowEngine(two_phases(), 0)
    assert engine.step({'soul': None}, 1) == [] and engine.step({}, 2) == []
    change, = engine.step({'soul': 3}, 3)
    assert (change.source.id, change.target.id, change.reason) == ('a', 'b', 'soul < 5')
    assert engine.entered_at == 3
    assert engine.step({'soul': 5}, 4)[0].target.id == 'a'


def test_duration_restarts_when_false_and_waits_while_unknown():
    flow = two_phases(Transition('a', 'b', (Condition('soul', 'unreadable', for_seconds=10),)))
    engine = FlowEngine(flow, 0)
    engine.step({'soul': None}, 0)
    engine.step({'soul': 7}, 5)                     # readable again: start over
    engine.step({'soul': None}, 6)
    assert engine.step({'soul': None}, 15) == []
    assert engine.step({}, 17) == []                # 11 s, but nobody looked
    assert engine.step({'soul': None}, 18)[0].target.id == 'b'


def test_time_logged_out_does_not_count_towards_a_duration():
    engine = FlowEngine(two_phases(Transition('a', 'b', (Condition('soul', 'unreadable', for_seconds=10),))), 0)
    engine.step({'soul': None}, 0)
    engine.restart_holds()
    assert engine.step({'soul': None}, 1200) == []
    assert engine.step({'soul': None}, 1210)


def test_all_conditions_of_a_transition_must_hold():
    engine = FlowEngine(two_phases(Transition('a', 'b', (LOW, Condition('mana', '>=', 100)))), 0)
    assert engine.step({'soul': 1, 'mana': 99}, 1) == []
    assert engine.step({'soul': 1}, 2) == []
    assert engine.step({'soul': 1, 'mana': 100}, 3)


def test_first_matching_transition_wins():
    flow = Flow('a', (Phase('a', 'A'), Phase('b', 'B'), Phase('c', 'C')),
                (Transition('a', 'c', (LOW,)), Transition('a', 'b', (LOW,))))
    assert FlowEngine(flow, 0).step({'soul': 1}, 1)[0].target.id == 'c'


def test_minimum_stay_delays_other_phases_but_never_the_end():
    flow = Flow('a', (Phase('a', 'A', min_stay_seconds=60), Phase('b', 'B'), Phase('end', 'End', ends_session=True)),
                (Transition(ANY, 'end', (Condition('boots_worn', 'is', True),)), Transition('a', 'b', (LOW,))))
    assert FlowEngine(flow, 0).step({'soul': 1}, 59) == []
    assert FlowEngine(flow, 0).step({'soul': 1}, 60)[0].target.id == 'b'
    assert FlowEngine(flow, 0).step({'soul': 1, 'boots_worn': True}, 1)[0].target.id == 'end'


def test_a_number_read_before_a_change_does_not_decide_the_next_one():
    flow = Flow('a', (Phase('a', 'A'), Phase('b', 'B'), Phase('c', 'C')),
                (Transition('a', 'b', (Condition('boots_worn', 'is', True),)), Transition('b', 'c', (ENOUGH,))))
    engine = FlowEngine(flow, 0)
    readings = {'boots_worn': True, 'soul': 200}
    assert [c.target.id for c in engine.step(readings, 1)] == ['b']
    assert [c.target.id for c in engine.step(readings, 2)] == ['c']


def test_one_step_never_loops():
    worn = (Condition('boots_worn', 'is', True),)
    flow = Flow('a', (Phase('a', 'A'), Phase('b', 'B'), Phase('c', 'C')),
                (Transition('a', 'b', worn), Transition('b', 'c', worn), Transition('c', 'a', worn)))
    assert [c.target.id for c in FlowEngine(flow, 0).step({'boots_worn': True}, 1)] == ['b', 'c']


def test_nothing_follows_the_end():
    flow = Flow('a', (Phase('a', 'A'), Phase('end', 'End', ends_session=True)),
                (Transition(ANY, 'end', (LOW,)), Transition(ANY, 'a', (ENOUGH,))))
    engine = FlowEngine(flow, 0)
    engine.step({'soul': 1}, 1)
    assert engine.step({'soul': 9}, 2) == [] and engine.phase.id == 'end'


def test_edited_flow_keeps_the_phase_or_starts_over_when_it_is_gone():
    engine = FlowEngine(two_phases(), 0)
    engine.step({'soul': 1}, 1)
    assert engine.replace(two_phases(ring='off'), 5) is None
    assert (engine.phase.id, engine.phase.ring, engine.entered_at) == ('b', 'off', 1)
    change = engine.replace(Flow('a', (Phase('a', 'A'),)), 9)
    assert (change.source.id, change.target.id, change.reason) == ('b', 'a', 'settings changed')


def test_snapshot_shows_progress_towards_each_exit():
    flow = two_phases(Transition('a', 'b', (Condition('soul', '>=', 200),)))
    snapshot = FlowEngine(flow, 0).snapshot({'soul': 143}, 12)
    assert snapshot['label'] == 'A' and snapshot['seconds'] == 12
    assert snapshot['exits'] == [{'to': 'b', 'label': 'B', 'when': 'soul 143/200'}]
    json.dumps(snapshot)


# --- validation and the saved form

@pytest.mark.parametrize('flow, expected', [
    (Flow('x', (Phase('a', 'A'),)), "first phase 'x' does not exist"),
    (Flow('a', (Phase('a', 'A'), Phase('a', 'B'))), "two phases are called 'a'"),
    (Flow('a', (Phase('a', 'A'), Phase('b', 'B'))), 'B: no transition leads here'),
    (two_phases(Transition('a', 'gone', (LOW,))), "phase 'gone' does not exist"),
    (two_phases(Transition('a', 'b', ())), 'has no condition'),
    (two_phases(Transition('a', 'b', (Condition('luck', '<', 5),))), "unknown sensor 'luck'"),
    (two_phases(Transition('a', 'b', (Condition('soul', 'is', True),))), "cannot be compared with 'is'"),
    (two_phases(Transition('a', 'b', (Condition('soul', '<', '5'),))), 'soul needs a number'),
    (two_phases(Transition('a', 'b', (Condition('session_minutes', 'unreadable'),))), 'never unreadable'),
    (two_phases(Transition('a', 'b', (LOW,)), spell=Spell('', interval=5)), 'no hotkey'),
    (two_phases(Transition('a', 'b', (LOW,)), spell=Spell('F1')), 'either a mana cost or an interval'),
    (two_phases(Transition('a', 'b', (LOW,)), ring='sometimes'), 'unknown ring choice'),
    (two_phases(Transition('a', 'b', (LOW,)), paused=('logout',)), "'logout' cannot be paused"),
    (two_phases(Transition('a', 'b', (LOW,)), paused=('relog',)), "'relog' cannot be paused"),
    (two_phases(Transition('a', 'b', (Condition('soul', '<', 10),)), Transition('b', 'a', (ENOUGH,))), 'back and forth'),
    (two_phases(Transition(ANY, 'b', (Condition('soul', '<', 10),)), Transition('b', 'a', (ENOUGH,))), 'back and forth'),
])
def test_problems_are_named(flow, expected):
    assert any(expected in problem for problem in problems(flow)), problems(flow)


def test_a_gap_between_thresholds_is_fine():
    assert problems(two_phases(Transition('a', 'b', (LOW,)), Transition('b', 'a', (Condition('soul', '>=', 10),)))) == []


@pytest.mark.parametrize('mode', ['wait', 'alternate', 'stop'])
@pytest.mark.parametrize('mana', [False, True])
def test_flows_from_cards_are_valid_and_survive_json(mode, mana):
    values = cards(rune_soul_enabled=True, rune_soul_mode=mode, rune_mana_enabled=mana, rune_mana_cost=985,
                   rune_fallback_mana_cost=440, rune_interval_max=15)
    flow = flow_from_cards(values, {'boots', 'timer'})
    assert problems(flow) == []
    assert from_dict(json.loads(json.dumps(to_dict(flow)))) == flow


@pytest.mark.parametrize('damage', [
    lambda d: d.update(version=2), lambda d: d.update(extra=1), lambda d: d.update(phases='a'),
    lambda d: d.update(initial=None), lambda d: d['phases'].append(None), lambda d: d['phases'][0].pop('label'),
    lambda d: d['phases'][0].update(id=['a']), lambda d: d['phases'][0].update(rings='off'),
    lambda d: d['phases'][0].update(paused='food'), lambda d: d['phases'][0].update(paused=[['food']]),
    lambda d: d['phases'][0].update(spell='F1'), lambda d: d['phases'][0].update(spell={'key': 5, 'interval': 1}),
    lambda d: d['phases'][0].update(spell={'key': 'F1', 'mana': 'lots'}),
    lambda d: d['phases'][0].update(ends_session='no'), lambda d: d['phases'][0].update(min_stay_seconds='1'),
    lambda d: d['transitions'].append({}), lambda d: d['transitions'][0].update(when=None),
    lambda d: d['transitions'][0].update(to=3), lambda d: d['transitions'][0].update(when=['soul']),
    lambda d: d['transitions'][0]['when'][0].update(sensor=['soul']),
    lambda d: d['transitions'][0]['when'][0].update(value=[5]),
    lambda d: d['transitions'][0]['when'][0].update(value=True),
    lambda d: d['transitions'][0]['when'][0].update(for_seconds=-1),
])
def test_damaged_files_give_a_flow_error_not_a_crash(damage):
    data = to_dict(two_phases())
    damage(data)
    with pytest.raises(FlowError):
        from_dict(data)


@pytest.mark.parametrize('data', [[], 'flow', 5, {}])
def test_something_else_entirely_is_a_flow_error(data):
    with pytest.raises(FlowError):
        from_dict(data)


def test_settings_accept_a_valid_flow_and_keep_the_old_one_otherwise():
    data = to_dict(two_phases())
    valid, errors = validate_settings({'flow': data}, DEFAULTS)
    assert valid['flow'] == data and not errors
    valid, errors = validate_settings({'flow': {**data, 'initial': 'x'}}, DEFAULTS)
    assert 'flow' not in valid and 'does not exist' in errors['flow']
    assert validate_settings({'flow': None}, DEFAULTS) == ({'flow': None}, {})


# --- the routine the cards describe

def test_alternate_mode_and_worn_boots_as_phases():
    values = cards(rune_soul_enabled=True, rune_soul_mode='alternate', rune_soul_minimum=5, rune_mana_enabled=True,
                   rune_mana_cost=985, rune_fallback_mana_cost=440, logout_timer_minutes=245)
    flow = flow_from_cards(values, {'boots', 'timer'})
    assert flow.phase('runemaking').spell == Spell('F11', mana=985)
    assert flow.phase('low_soul').spell == Spell('F12', makes_rune=False, mana=440)
    assert (flow.phase('low_soul').ring, flow.phase('low_soul').boots) == ('off', 'off')
    back = next(t for t in flow.transitions if t.source == 'low_soul')
    assert back.when == (Condition('soul', '>=', 100),)
    winding_down = flow.phase('winding_down')
    assert (winding_down.spell.key, winding_down.ring, winding_down.cast_needs) == ('F12', 'off', ())
    assert flow.exits('low_soul')[0].target == 'end'            # session time has priority


def test_low_soul_without_rest_keeps_the_boots_on_and_never_resumes_below_the_cost():
    values = cards(rune_soul_enabled=True, rune_soul_minimum=120, rune_soul_resume=100, rune_soul_rest_enabled=False)
    flow = flow_from_cards(values, set())
    assert (flow.phase('low_soul').ring, flow.phase('low_soul').boots) == ('with_runes', 'on')
    assert next(t for t in flow.transitions if t.source == 'low_soul').when[0].value == 120


def test_worn_boots_end_the_session_at_once_without_a_soul_area():
    flow = flow_from_cards(cards(soul_region=None), {'boots'})
    assert flow.phase('winding_down') is None
    assert flow.transitions[0].target == 'end' and 'no soul area' in flow.transitions[0].reason


def test_soul_is_not_read_when_nothing_uses_it():
    flow = flow_from_cards(cards(), set())
    assert flow.sensors('runemaking') == set() and [p.id for p in flow.phases] == ['runemaking']


def test_saved_flow_replaces_the_cards_and_lists_what_it_still_needs():
    flow = two_phases(spell=Spell('F9', mana=50))
    values = {**deepcopy(DEFAULTS), 'flow': to_dict(flow)}
    assert active_flow(values, {'timer', 'boots'}) == flow
    assert setup_issues(values) == ['select the soul area (Runes card)', 'select the mana area (Runes card)',
                                    'turn on Runes (Activities page)']
    values.update(soul_region=REGION, mana_region=REGION, rune_enabled=True)
    assert setup_issues(values) == []
    assert "'F9' is not a valid hotkey" in setup_issues(values, valid_key=lambda key: False)[0]
    assert setup_issues(values, can_read=lambda font: font != 'mana') == ['teach the mana digits (Runes card)']
    assert setup_issues(DEFAULTS) == []


def test_a_flow_saved_with_removed_activities_still_loads():
    from src.flow import Flow, from_dict, to_dict
    data = to_dict(Flow('a', (Phase('a', 'A', paused=('chat',)),)))
    data['phases'][0]['paused'] = ['fish', 'tab', 'chat']
    assert from_dict(data).phase('a').paused == ('chat',)

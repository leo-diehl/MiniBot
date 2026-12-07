"""Editing a flow: drafts may be unfinished, but nothing unfinished can run."""

import json
from copy import deepcopy

import pytest

from src.flow import ANY, Condition, Flow, FlowError, Phase, Spell, Transition, from_dict, parse
from src.flow_editor import (FlowDraft, describe_phase, describe_rule, number, test_name as name_of_test,
                             tests_for as choices_for)
from src.flow_settings import flow_from_cards
from src.managers import config_manager
from src.managers.settings_manager import DEFAULTS, SettingsManager, validate_settings

REGION = {'left': 1, 'top': 2, 'width': 20, 'height': 12}


@pytest.fixture
def draft():
    values = {**deepcopy(DEFAULTS), 'rune_enabled': True, 'rune_key': 'F11', 'rune_fallback_key': 'F12',
              'soul_region': REGION, 'rune_soul_enabled': True, 'rune_soul_mode': 'alternate', 'rune_soul_minimum': 5,
              'rune_mana_enabled': True, 'rune_mana_cost': 985, 'rune_fallback_mana_cost': 440}
    return FlowDraft.from_flow(flow_from_cards(values, {'boots', 'timer'}))


def test_build_fishing_while_mana_refills_from_scratch():
    draft = FlowDraft.from_flow(Flow('start', (Phase('start', 'Casting'),)))
    draft.set_spell_mode('start', 'mana')
    draft.set_spell('start', 'key', ' F11 ')
    draft.set_spell('start', 'mana', '985')
    draft.set_paused('start', 'fish', True)
    fishing = draft.add_phase()
    draft.set_label(fishing, 'Fishing')
    draft.set_ring(fishing, 'off')
    assert draft.problems() == ['Fishing: no transition leads here']
    draft.add_rule('start')
    assert draft.problems() == ['Casting → Fishing: soul needs a number']
    draft.set_sensor(0, 0, 'mana')
    draft.set_value(0, 0, '985')
    draft.add_rule(fishing)
    draft.set_sensor(1, 0, 'mana')
    draft.set_test(1, 0, 'is at least')
    draft.set_value(1, 0, '2000')
    assert draft.problems() == []
    assert draft.flow() == Flow('start', (
        Phase('start', 'Casting', Spell('F11', mana=985), paused=('fish',)), Phase(fishing, 'Fishing', ring='off')), (
        Transition('start', fishing, (Condition('mana', '<', 985),)),
        Transition(fishing, 'start', (Condition('mana', '>=', 2000),))))


def test_every_edit_gives_a_draft_that_can_be_saved_and_undone(draft):
    """Whatever was clicked, the draft still loads, and undo returns to the exact start."""
    start = deepcopy(draft.data)
    new = []
    edits = [
        lambda: new.append(draft.add_phase()), lambda: draft.set_label(new[0], ''), lambda: draft.add_rule(ANY),
        lambda: draft.add_rule('low_soul'), lambda: draft.set_target(len(draft.transitions) - 1, new[0]),
        lambda: draft.add_condition(0), lambda: draft.set_sensor(0, 1, 'boots_worn'), lambda: draft.set_test(0, 1, 'no'),
        lambda: draft.set_sensor(0, 1, 'soul'), lambda: draft.set_test(0, 1, 'cannot be read'),
        lambda: draft.set_duration(0, 1, '9x'), lambda: draft.set_test(0, 1, 'is below'),
        lambda: draft.remove_condition(0, 0), lambda: draft.remove_condition(0, 0),
        lambda: draft.set_spell_mode('runemaking', 'interval'), lambda: draft.set_spell('runemaking', 'interval_max', 'a'),
        lambda: draft.set_spell('runemaking', 'makes_rune', False), lambda: draft.set_spell_mode('runemaking', 'none'),
        lambda: draft.set_min_stay('low_soul', '30'), lambda: draft.set_paused('low_soul', 'food', True),
        lambda: draft.set_untick('low_soul', True), lambda: draft.set_paused('low_soul', 'food', False),
        lambda: draft.set_needs_soul('low_soul', False), lambda: draft.set_ends_session('winding_down', True),
        lambda: draft.set_ends_session('winding_down', False), lambda: draft.set_initial('low_soul'),
        lambda: draft.remove_phase('runemaking'), lambda: draft.move_rule_up(len(draft.transitions) - 1),
        lambda: draft.remove_rule(0)]
    for edit in edits:
        edit()
        saved = json.loads(json.dumps(draft.data))
        names = FlowDraft(saved).names()
        for phase in parse(saved).phases:
            assert describe_phase(phase)
        for transition in parse(saved).transitions:
            assert describe_rule(transition, names)
        draft.problems()
    while draft.can_undo:
        draft.undo()
    assert draft.data == start


def test_typing_is_one_undo_step_per_field(draft):
    for text in ('W', 'Wa', 'Wait'):
        draft.set_label('low_soul', text)
    draft.set_min_stay('low_soul', '5')
    draft.undo()
    assert draft.phase('low_soul')['label'] == 'Wait' and 'min_stay_seconds' not in draft.phase('low_soul')
    draft.undo()
    assert draft.phase('low_soul')['label'] == 'Low soul'


def test_removing_a_phase_removes_its_rules_but_the_first_phase_stays(draft):
    draft.remove_phase('low_soul')
    assert all('low_soul' not in (t['from'], t['to']) for t in draft.transitions)
    assert draft.problems() == []
    draft.remove_phase('runemaking')
    assert draft.phase('runemaking')


def test_an_ending_keeps_only_its_name(draft):
    draft.set_ends_session('winding_down', True)
    assert draft.phase('winding_down') == {'id': 'winding_down', 'label': 'Winding down', 'ends_session': True}
    assert draft.rules('winding_down') == []


def test_wording_of_a_changed_rule_does_not_describe_the_old_one(draft):
    index = next(i for i, t in draft.rules('winding_down'))
    draft.set_value(index, 0, '150')
    assert 'soul restored' in draft.transitions[index]['reason']      # only the number changed
    draft.set_sensor(index, 0, 'phase_minutes')
    assert 'reason' not in draft.transitions[index] and 'incident' not in draft.transitions[index]


def test_rules_move_only_among_those_of_the_same_phase(draft):
    first, second = [i for i, _ in draft.rules('winding_down')]
    before = deepcopy(draft.transitions)
    draft.move_rule_up(second)
    assert (draft.transitions[first], draft.transitions[second]) == (before[second], before[first])
    draft.move_rule_up(first)
    assert draft.transitions[first] == before[second]


def test_equal_names_stay_distinguishable_and_are_a_problem(draft):
    draft.set_label('low_soul', 'Winding down')
    names = draft.names()
    assert len(set(names.values())) == len(names)
    assert "two phases are called 'Winding down'" in draft.problems()


@pytest.mark.parametrize('text, value', [('5', 5), (' 12 ', 12), ('', ''), ('-3', '-3'), ('1.5', '1.5'), ('²', '²')])
def test_numbers_are_whole_or_stay_text(text, value):
    assert number(text) == value


def test_each_sensor_offers_only_tests_that_make_sense():
    assert list(choices_for('boots_worn')) == ['yes', 'no']
    assert 'cannot be read' in choices_for('soul') and 'cannot be read' not in choices_for('session_minutes')
    assert name_of_test({'sensor': 'boots_worn', 'op': 'is', 'value': False}) == 'no'


def test_something_that_is_not_a_flow_cannot_be_edited():
    for data in ({'version': 1, 'phases': 'x'}, 5, {'version': 1, 'initial': 'a', 'phases': [{'id': 'a', 'label': 'A'}],
                 'transitions': [{'from': 'a', 'to': 'a', 'when': [{'sensor': 'luck', 'op': '<'}]}]}):
        with pytest.raises(FlowError):
            FlowDraft(data)


def test_descriptions_read_like_sentences(draft):
    flow, names = draft.flow(), draft.names()
    assert describe_phase(flow.phase('low_soul')) == 'Casts F12 at 440 mana (not a rune) · ring on while making runes'
    assert describe_phase(flow.phase('end')) == 'Logs out and ends the session'
    rules = [describe_rule(t, names) for t in flow.transitions]
    assert '→ Low soul when soul < 5' in rules
    assert '→ End of session when soul unreadable for 10 min' in rules


def test_rules_from_any_phase_go_first_wherever_they_are_listed():
    worn = (Condition('boots_worn', 'is', True),)
    flow = Flow('a', (Phase('a', 'A'), Phase('b', 'B'), Phase('c', 'C')),
                (Transition('a', 'b', worn), Transition(ANY, 'c', worn)))
    assert [t.target for t in flow.exits('a')] == ['c', 'b']


def test_unfinished_drafts_are_saved_but_never_become_the_flow(draft):
    draft.set_label('low_soul', '')
    valid, errors = validate_settings({'flow_draft': draft.data, 'flow_custom': True}, DEFAULTS)
    assert valid == {'flow_draft': draft.data, 'flow_custom': True} and not errors
    with pytest.raises(FlowError):
        from_dict(draft.data)


def test_flow_written_into_setup_json_by_hand_opens_on_the_flow_page(draft, tmp_path, monkeypatch):
    path = tmp_path / 'setup.json'
    path.write_text(json.dumps({'flow': draft.data}))
    monkeypatch.setattr(config_manager, 'SETUP_FILE', str(path))
    values = SettingsManager().values
    assert values['flow_custom'] and values['flow_draft'] == draft.data

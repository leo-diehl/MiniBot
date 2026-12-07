"""Which flow a session runs: the one saved in settings, or one built from the cards.

setup.json's "flow" is null by default. Then the Runes, Worn boots and Timer
cards describe the routine, and flow_from_cards() turns them into phases.
A saved flow replaces that routine completely; the cards' switches still turn
whole features on and off.
"""

from src.flow import ANY, UNREADABLE, Condition, Flow, Phase, Spell, Transition, from_dict

UNREADABLE_SOUL_SECONDS = 600   # worn boots: log out anyway if soul stays unreadable this long


def _spell(values, alternate=False):
    """The rune or the alternate spell as set on the Runes card; None if it cannot be cast."""
    prefix = 'rune_fallback' if alternate else 'rune'
    key = (values.get(f'{prefix}_key') or '').strip()
    if not key:
        return None
    if values.get('rune_mana_enabled'):
        mana = values.get(f'{prefix}_mana_cost')
        return Spell(key, not alternate, mana=mana) if mana else None
    return Spell(key, not alternate, interval=values[f'{prefix}_interval'],
                 interval_max=None if alternate else values.get('rune_interval_max'))


def flow_from_cards(values, switched_on):
    """`switched_on`: the features that are on and completely set up."""
    runes = bool(values.get('rune_enabled'))
    soul_aware = runes and bool(values.get('rune_soul_enabled'))
    needs = ('soul',) if soul_aware else ()
    phases = [Phase('runemaking', 'Making runes' if runes else 'Running', _spell(values), cast_needs=needs)]
    transitions = []

    if 'timer' in switched_on:
        transitions.append(Transition(
            ANY, 'end', (Condition('session_minutes', '>=', values['logout_timer_minutes']),),
            'session time reached', 'session_timer'))

    if 'boots' in switched_on:
        worn = (Condition('boots_worn', 'is', True),)
        if values.get('boots_soul_wait_enabled') and values.get('soul_region'):
            phases.append(Phase('winding_down', 'Winding down', _spell(values, alternate=True), ring='off',
                                idle_note='boots worn out, no alternate spell set'))
            transitions += [
                Transition(ANY, 'winding_down', worn, 'soft boots worn out', 'boots_worn'),
                Transition('winding_down', 'end',
                           (Condition('soul', '>=', values.get('boots_soul_target') or 200),),
                           'soft boots worn out and soul restored', 'boots_worn'),
                Transition('winding_down', 'end',
                           (Condition('soul', UNREADABLE, for_seconds=UNREADABLE_SOUL_SECONDS),),
                           'soft boots worn out and soul unreadable for 10 min', 'boots_worn')]
        else:
            reason = 'soft boots worn out'
            if values.get('boots_soul_wait_enabled'):
                reason += ' (not waiting for soul: no soul area selected)'
            transitions.append(Transition(ANY, 'end', worn, reason, 'boots_worn'))

    if soul_aware:
        minimum = values['rune_soul_minimum']
        low, enough = (Condition('soul', '<', minimum),), (Condition('soul', '>=', minimum),)
        if values['rune_soul_mode'] == 'stop':
            # No way back by itself: the switches go off until the user turns them on again.
            phases.append(Phase('soul_stop', 'Stopped: low soul', paused=('rune', 'ring'), untick_paused=True))
            transitions.append(Transition('runemaking', 'soul_stop', low, 'soul is low', 'soul_stop'))
        else:
            alternate = values['rune_soul_mode'] == 'alternate'
            phases.append(Phase('low_soul', 'Low soul', _spell(values, alternate=True) if alternate else None,
                                cast_needs=needs,
                                idle_note='no alternate spell set' if alternate else 'waiting for soul'))
            transitions += [Transition('runemaking', 'low_soul', low, 'soul is low'),
                            Transition('low_soul', 'runemaking', enough, 'soul recovered')]

    if any(t.target == 'end' for t in transitions):
        phases.append(Phase('end', 'End of session', ends_session=True))
    return Flow('runemaking', tuple(phases), tuple(transitions))


def active_flow(values, switched_on):
    """The flow to run. Raises FlowError when the saved one is broken."""
    if values.get('flow') is not None:
        return from_dict(values['flow'])
    return flow_from_cards(values, switched_on)


def saved_flow_areas(values):
    """{setting key: name} of the number areas a saved flow reads."""
    if values.get('flow') is None:
        return {}
    flow = from_dict(values['flow'])
    areas = {'soul_region': 'soul area'} if any('soul' in flow.sensors(phase.id) for phase in flow.phases) else {}
    return {**areas, 'mana_region': 'mana area'} if flow.uses_mana else areas


def setup_issues(values, valid_key=lambda key: True):
    """What a saved flow still needs from the cards before a session can start."""
    if values.get('flow') is None:
        return []               # the cards check themselves
    flow = from_dict(values['flow'])
    issues = [f'select the {name}' for key, name in saved_flow_areas(values).items() if not values.get(key)]
    if any('boots_worn' in flow.sensors(phase.id) for phase in flow.phases) and not values.get('boots_enabled'):
        issues.append('turn on Worn boots')
    if any(phase.spell for phase in flow.phases) and not values.get('rune_enabled'):
        issues.append('turn on Runes')
    issues += [f'{phase.label}: {phase.spell.key!r} is not a valid hotkey' for phase in flow.phases
               if phase.spell and not valid_key(phase.spell.key)]
    return issues

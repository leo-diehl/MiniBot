"""Which flow a session runs: the one saved in settings, or one built from the cards.

setup.json's "flow" is null by default. Then the Runes, Worn boots and Timer
cards describe the routine, and flow_from_cards() turns them into phases.
With the Flow page on Custom, "flow" replaces that routine completely; the
cards' switches still turn whole features on and off. The page's draft becomes
"flow" once it has no problems (and, while the bot runs, only with Apply).
"""

from src.flow import ANY, UNREADABLE, Condition, Flow, Phase, Spell, Transition, from_dict

UNREADABLE_SOUL_SECONDS = 600   # worn boots: log out anyway if soul stays unreadable this long
RESTOCK_PAUSED = ('fish', 'tab', 'dance', 'chat')   # they use the mouse or type, or could cover the containers
RESTOCK_AGAIN_MINUTES = 15      # out of blanks: look again, the supply may have been refilled
SUPPLY_SENSORS = {'capacity', 'blanks', 'finished_runes'}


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
        # With spares, worn-out boots are only the end once no other pair can be put on.
        spares = bool(values.get('boots_swap_enabled'))
        worn = (Condition('boots_out' if spares else 'boots_worn', 'is', True),)
        what = 'out of soft boots' if spares else 'soft boots worn out'
        if values.get('boots_soul_wait_enabled') and values.get('soul_region'):
            phases.append(Phase('winding_down', 'Winding down', _spell(values, alternate=True), ring='off',
                                idle_note='boots worn out, no alternate spell set'))
            transitions += [
                Transition(ANY, 'winding_down', worn, what, 'boots_worn'),
                Transition('winding_down', 'end',
                           (Condition('soul', '>=', values.get('boots_soul_target') or 200),),
                           f'{what} and soul restored', 'boots_worn'),
                Transition('winding_down', 'end',
                           (Condition('soul', UNREADABLE, for_seconds=UNREADABLE_SOUL_SECONDS),),
                           f'{what} and soul unreadable for 10 min', 'boots_worn')]
        else:
            reason = what
            if values.get('boots_soul_wait_enabled'):
                reason += ' (not waiting for soul: no soul area selected)'
            transitions.append(Transition(ANY, 'end', worn, reason, 'boots_worn'))

    if soul_aware:
        minimum = values['rune_soul_minimum']
        resume = max(minimum, values.get('rune_soul_resume') or 0)
        low, enough = (Condition('soul', '<', minimum),), (Condition('soul', '>=', resume),)
        if values['rune_soul_mode'] == 'stop':
            # No way back by itself: the switches go off until the user turns them on again.
            phases.append(Phase('soul_stop', 'Stopped: low soul', paused=('rune', 'ring'), untick_paused=True))
            transitions.append(Transition('runemaking', 'soul_stop', low, 'soul is low', 'soul_stop'))
        else:
            alternate = values['rune_soul_mode'] == 'alternate'
            rest = {'ring': 'off', 'boots': 'off'} if values.get('rune_soul_rest_enabled') else {}
            phases.append(Phase('low_soul', 'Low soul', _spell(values, alternate=True) if alternate else None,
                                cast_needs=needs, **rest,
                                idle_note='no alternate spell set' if alternate else 'waiting for soul'))
            transitions += [Transition('runemaking', 'low_soul', low, 'soul is low'),
                            Transition('low_soul', 'runemaking', enough, 'soul recovered')]

    if runes and 'restock' in switched_on:
        phases += [Phase('restocking', 'Restocking', idle_note='moving runes', task='restock', paused=RESTOCK_PAUSED),
                   Phase('no_blanks', 'Out of blanks', _spell(values, alternate=True), ring='off',
                         idle_note='out of blank runes, no alternate spell set')]
        transitions += [
            Transition('runemaking', 'restocking', (Condition('blanks', '<', 1),), 'out of blank runes'),
            Transition('restocking', 'runemaking', (Condition('restocked', 'is', True),), 'restocked'),
            Transition('restocking', 'no_blanks', (Condition('restock_failed', 'is', True),),
                       'could not restock', 'restock_failed'),
            Transition('no_blanks', 'runemaking', (Condition('blanks', '>=', 1),), 'blank runes are back')]
        if values.get('soul_region'):
            transitions += [
                Transition('no_blanks', 'end', (Condition('soul', '>=', values.get('boots_soul_target') or 200),),
                           'out of blank runes and soul restored', 'out_of_blanks'),
                Transition('no_blanks', 'end', (Condition('soul', UNREADABLE, for_seconds=UNREADABLE_SOUL_SECONDS),),
                           'out of blank runes and soul unreadable for 10 min', 'out_of_blanks')]
        transitions.append(Transition('no_blanks', 'restocking',
                                      (Condition('phase_minutes', '>=', RESTOCK_AGAIN_MINUTES),), 'looking for blanks again'))

    phases.sort(key=lambda phase: phase.id == 'winding_down')    # shown in the order they usually happen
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
    read = {sensor for phase in flow.phases for sensor in flow.sensors(phase.id)}
    areas = {'soul_region': 'soul area'} if 'soul' in read else {}
    return {**areas, 'mana_region': 'mana area'} if flow.uses_mana else areas


def setup_issues(values, valid_key=lambda key: True, can_read=lambda font: True):
    """What a custom flow still needs before a session can start. FlowError if it is unfinished."""
    if not values.get('flow_custom') and values.get('flow') is None:
        return []               # the cards check themselves
    data = values.get('flow_draft') if values.get('flow_custom') else values['flow']
    flow = from_dict(data)
    issues = []
    for key, name in saved_flow_areas({'flow': data}).items():
        if not values.get(key):
            issues.append(f'select the {name} (Runes card)')
        elif not can_read(name.split()[0]):
            issues.append(f'teach the {name.split()[0]} digits (Runes card)')
    sensors = {sensor for phase in flow.phases for sensor in flow.sensors(phase.id)}
    if sensors & {'boots_worn', 'boots_out'} and not values.get('boots_enabled'):
        issues.append('turn on Worn boots (Session page)')
    if 'boots_out' in sensors and not values.get('boots_swap_enabled'):
        issues.append('tick "Put on a spare pair first" (Worn boots card)')
    if (sensors & SUPPLY_SENSORS or any(phase.task == 'restock' for phase in flow.phases)) and not values.get('restock_enabled'):
        issues.append('turn on Rune restocking (Activities page)')
    if any(phase.spell for phase in flow.phases) and not values.get('rune_enabled'):
        issues.append('turn on Runes (Activities page)')
    if any(phase.boots == 'off' for phase in flow.phases) and not values.get('boots_enabled'):
        issues.append('turn on Worn boots (Session page) to take the boots off')
    issues += [f'{phase.label}: {phase.spell.key!r} is not a valid hotkey' for phase in flow.phases
               if phase.spell and not valid_key(phase.spell.key)]
    return issues

"""A saved Custom flow (setup.json's "flow"): which areas it reads and what it still needs.

setup.json's "flow" is null by default. Then the Runes, Worn boots and Timer
cards describe the routine, and src/routine.py turns them into phases.
With the Flow page on Custom, "flow" replaces that routine completely; the
cards' switches still turn whole features on and off. The page's draft becomes
"flow" once it has no problems (and, while the bot runs, only with Apply).
"""

from src.flow import from_dict

SUPPLY_SENSORS = {'capacity', 'blanks', 'finished_runes'}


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

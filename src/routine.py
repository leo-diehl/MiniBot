"""The routine: the spells and the flow the bot runs, as the interface edits them.

    {'spells': [...], 'flow': {'initial', 'phases', 'rules'}}

is what web/src/model/flow.ts calls Spell and Flow, with the same names, and
"routine" in setup.json. There is one flow: switches and quick choices edit it,
and a part that is not wanted is kept but off. to_flow() turns it into what
FlowEngine runs. carry_over() makes the first one from the settings of older
versions, so nobody has to set their spells and phases up again.

tests/shared/flows.json holds examples that this file and the interface must
both decide the same way.
"""

from dataclasses import replace

from src.flow import ANY, Condition, Flow, FlowError, Phase, Spell, Transition, from_dict, problems

RUNE_SOUL = 5                   # what one sudden death cast uses
RUNES_PER_CAST = 3              # and what it makes
BOOTS_SENSORS = {'boots_worn', 'boots_out'}
SUPPLY_SENSORS = {'capacity', 'blanks', 'finished_runes'}
RUNE_MARKS = {'rest', 'out_of_blanks'}     # no reason to rest for soul or to fetch blanks when nothing is cast
UNREADABLE_SOUL_SECONDS = 600   # end the session anyway if soul stays unreadable this long
RESTOCK_PAUSED = ('dance', 'chat')   # they type, or could cover the containers
RESTOCK_AGAIN_MINUTES = 15      # out of blanks: look again, the supply may have been refilled

# What a usual rule is for: the reason in the log, and the incident report it writes.
MARKS = {
    'session_end': ('session time reached', 'session_timer'),
    'boots_out': ('out of soft boots', 'boots_worn'),
    'wound_down': ('out of soft boots and soul restored', 'boots_worn'),
    'wound_down_unreadable': ('out of soft boots and soul unreadable for 10 min', 'boots_worn'),
    'rest': ('soul is low', None),
    'recover': ('soul recovered', None),
    'out_of_blanks': ('out of blank runes', None),
    'restocked': ('restocked', None),
    'restock_failed': ('could not restock', 'restock_failed'),
    'blanks_back': ('blank runes are back', None),
    'blanks_end': ('out of blank runes and soul restored', 'out_of_blanks'),
    'blanks_end_unreadable': ('out of blank runes and soul unreadable for 10 min', 'out_of_blanks'),
    'look_again': ('looking for blanks again', None),
}
# What a usual phase says when it has no spell.
IDLE_NOTES = {'low_soul': 'waiting for soul', 'restocking': 'moving runes', 'no_blanks': 'out of blank runes',
              'winding_down': 'waiting for soul'}


# --- running it -------------------------------------------------------------

def _spell(spell):
    if spell is None:
        return None
    mana = spell.get('mana') or None
    every = None if mana else spell.get('every') or None
    return Spell(spell['hotkey'], spell['makesRune'], mana=mana, interval=every,
                 interval_max=spell.get('everyMax') if every else None)


def _phase(raw, spells):
    if raw.get('spell') and raw['spell'] not in spells:
        spell, uses_soul = Spell(''), False         # deleted: the empty hotkey is reported as a problem
    else:
        found = spells.get(raw.get('spell'))
        spell, uses_soul = _spell(found), bool(found and found['soul'])
    alone = raw['ring'] == 'alone'
    job = raw.get('job')
    return Phase(raw['id'], raw['label'], spell, cast_needs=('soul',) if uses_soul else (),
                 ring='with_runes' if alone else raw['ring'], boots=raw['boots'],
                 task='restock' if job == 'restock' else None,
                 paused=tuple(raw['paused']) + (('ring',) if alone else ()),
                 min_stay_seconds=raw.get('minStay') or 0, ends_session=job == 'end',
                 bed=bool(raw.get('bed')), sleep=bool(raw.get('sleep')), usual=bool(raw.get('mark')),
                 **({'idle_note': IDLE_NOTES[raw['mark']]} if raw.get('mark') in IDLE_NOTES else {}))


def to_flow(data, on=None):
    """The flow to run or to check. `on`: the features that are on and set up; None checks it with everything on.

    A rule that needs a feature that is off is never taken.
    """
    spells = {spell['id']: spell for spell in data['spells']}
    phases = tuple(_phase(raw, spells) for raw in data['flow']['phases'])
    restocking = {phase.id for phase in phases if phase.task == 'restock'}
    transitions = []
    for raw in data['flow']['rules']:
        when = tuple(Condition(c['sensor'], c['op'], c.get('value'), c.get('forSeconds') or 0) for c in raw['when'])
        sensors = {c.sensor for c in when}
        skipped = on is not None and (
            'restock' not in on and (sensors & SUPPLY_SENSORS or raw['to'] in restocking)
            or 'boots' not in on and sensors & BOOTS_SENSORS
            or 'rune' not in on and raw.get('mark') in RUNE_MARKS)
        reason, incident = MARKS.get(raw.get('mark'), ('', None))
        transitions.append(Transition(raw['from'], raw['to'], when, reason, incident, off=bool(raw.get('off') or skipped)))
    return Flow(data['flow']['initial'], phases, tuple(transitions))


def _in_use(flow):
    """Without the rules that are off and the phases nothing leads to.

    A part that is switched off while the bot is in it is gone, so the engine starts over instead of waiting there.
    """
    transitions = tuple(t for t in flow.transitions if not t.off)
    reached, waiting = set(), [flow.initial]
    while waiting:
        phase_id = waiting.pop()
        if phase_id not in reached:
            reached.add(phase_id)
            waiting += [t.target for t in replace(flow, transitions=transitions).exits(phase_id)]
    return Flow(flow.initial, tuple(replace(phase, usual=False) for phase in flow.phases if phase.id in reached),
                tuple(t for t in transitions if t.source == ANY or t.source in reached))


def active_flow(routine, switched_on):
    """The flow to run. `switched_on`: the features that are on and completely set up. FlowError when it cannot run."""
    flow = to_flow(routine, switched_on)
    found = problems(flow)
    if found:
        raise FlowError(*found)
    return _in_use(flow)


# --- saving it --------------------------------------------------------------

TEXT, FLAG, NUMBER = (str,), (bool,), (int, float, type(None))
SPELL = {'id': TEXT, 'name': TEXT, 'hotkey': TEXT, 'mana': NUMBER, 'every': NUMBER, 'everyMax': NUMBER, 'soul': NUMBER,
         'makesRune': FLAG}
PHASE = {'id': TEXT, 'label': TEXT, 'spell': (str, type(None)), 'ring': TEXT, 'boots': TEXT, 'paused': (list,),
         'mark': TEXT, 'minStay': NUMBER, 'job': (str, type(None)), 'bed': FLAG, 'sleep': FLAG}
RULE = {'id': TEXT, 'from': TEXT, 'to': (str, type(None)), 'when': (list,), 'mark': TEXT, 'off': FLAG}
CONDITION = {'sensor': TEXT, 'op': TEXT, 'value': (int, float, bool, type(None)), 'forSeconds': NUMBER}
NEEDED = {'id', 'name', 'hotkey', 'mana', 'every', 'soul', 'makesRune', 'label', 'spell', 'ring', 'boots', 'paused',
          'from', 'to', 'when', 'sensor', 'op'}


def _shaped(data, shape, what):
    if not isinstance(data, dict):
        raise FlowError(f'{what}: expected named values')
    missing, unknown = (NEEDED & set(shape)) - set(data), set(data) - set(shape)
    if missing or unknown:
        raise FlowError(f"{what}: {'no' if missing else 'unknown'} {', '.join(sorted(missing or unknown))}")
    for name, value in data.items():
        if not isinstance(value, shape[name]) or (isinstance(value, bool) and bool not in shape[name]):
            raise FlowError(f'{what}: {name} has the wrong type')
    return data


def _listed(data, shape, what):
    if not isinstance(data, list):
        raise FlowError(f'the {what}s must be a list')
    return [_shaped(item, shape, f'{what} {number}') for number, item in enumerate(data, 1)]


def check_flow(flow):
    """FlowError if this is not a flow at all. An unfinished one is fine: Start lists what it misses."""
    if not isinstance(flow, dict) or set(flow) != {'initial', 'phases', 'rules'} or not isinstance(flow['initial'], str):
        raise FlowError('not a flow')
    for phase in _listed(flow['phases'], PHASE, 'phase'):
        if not all(isinstance(name, str) for name in phase['paused']):
            raise FlowError('paused must list names')
    for rule in _listed(flow['rules'], RULE, 'rule'):
        _listed(rule['when'], CONDITION, 'condition')
    return flow


def check_spells(spells):
    return _listed(spells, SPELL, 'spell')


# --- from the settings of older versions -----------------------------------

def carry_over(values):
    """{'spells', 'flow'} that do what these settings did.

    Two things differ on purpose: a spell that uses no soul goes on while soul
    cannot be read, and "Stop runes and rings" at low soul became just waiting.
    """
    if values.get('flow') is not None:
        return _from_custom(from_dict(values['flow']), bool(values.get('bed_training_enabled')),
                            bool(values.get('timer_sleep_enabled')))
    return _from_cards(values)


def _card_spell(values, prefix, **about):
    by_mana = values.get('rune_mana_enabled')
    return {**about, 'hotkey': (values.get(f'{prefix}_key') or '').strip(),
            'mana': values.get(f'{prefix}_mana_cost') if by_mana else None,
            'every': None if by_mana else values.get(f'{prefix}_interval')}


def _from_cards(values):
    soul_aware = bool(values.get('rune_soul_enabled'))
    reads_soul = bool(values.get('soul_region'))
    spells = [_card_spell(values, 'rune', id='sd', name='Sudden death', soul=RUNE_SOUL if soul_aware else 0, makesRune=True),
              _card_spell(values, 'rune_fallback', id='alternate', name='Alternate spell', soul=0, makesRune=False)]
    if values.get('rune_interval_max') and not values.get('rune_mana_enabled'):
        spells[0]['everyMax'] = values['rune_interval_max']
    spells = [spell for spell in spells if spell['hotkey']]
    ready = {spell['id'] for spell in spells if spell['mana'] or spell['every']}
    rune, alternate = ('sd' if 'sd' in ready else None), ('alternate' if 'alternate' in ready else None)
    rests = bool(values.get('rune_soul_rest_enabled'))
    minimum = values['rune_soul_minimum']
    restored = values.get('boots_soul_target') or 200
    winds_down = bool(values.get('boots_soul_wait_enabled')) and reads_soul

    def phase(mark, label, spell=None, **more):
        name = {'start': 'runemaking'}.get(mark, mark)
        return {'id': name, 'label': label, 'mark': mark, 'spell': spell, 'ring': 'with_runes', 'boots': 'on',
                'paused': [], **more}

    def rule(mark, source, target, sensor, op, value, seconds=None, on=True):
        condition = {'sensor': sensor, 'op': op, 'value': value, **({'forSeconds': seconds} if seconds else {})}
        return {'id': mark, 'mark': mark, 'from': source, 'to': target, 'when': [condition], **({} if on else {'off': True})}

    return {'spells': spells, 'flow': {'initial': 'runemaking', 'phases': [
        phase('start', 'Making runes', rune),
        phase('low_soul', 'Low soul', alternate if values['rune_soul_mode'] == 'alternate' else None,
              **({'ring': 'off', 'boots': 'off'} if rests else {})),
        phase('restocking', 'Restocking', job='restock', paused=list(RESTOCK_PAUSED)),
        phase('no_blanks', 'Out of blanks', alternate, ring='off'),
        phase('winding_down', 'Winding down', alternate, ring='off'),
        phase('end', 'End of session', job='end', bed=bool(values.get('bed_training_enabled')),
              sleep=bool(values.get('timer_sleep_enabled'))),
    ], 'rules': [
        rule('session_end', ANY, 'end', 'session_minutes', '>=', values['logout_timer_minutes'],
             on=bool(values.get('timer_enabled'))),
        rule('boots_out', ANY, 'winding_down' if winds_down else 'end', 'boots_out', 'is', True),
        rule('rest', 'runemaking', 'low_soul', 'soul', '<', minimum, on=soul_aware),
        rule('out_of_blanks', 'runemaking', 'restocking', 'blanks', '<', 1),
        rule('recover', 'low_soul', 'runemaking', 'soul', '>=', max(minimum, values.get('rune_soul_resume') or 0)),
        rule('restocked', 'restocking', 'runemaking', 'restocked', 'is', True),
        rule('restock_failed', 'restocking', 'no_blanks', 'restock_failed', 'is', True),
        rule('blanks_back', 'no_blanks', 'runemaking', 'blanks', '>=', 1),
        rule('blanks_end', 'no_blanks', 'end', 'soul', '>=', restored, on=reads_soul),
        rule('blanks_end_unreadable', 'no_blanks', 'end', 'soul', 'unreadable', None, UNREADABLE_SOUL_SECONDS, on=reads_soul),
        rule('look_again', 'no_blanks', 'restocking', 'phase_minutes', '>=', RESTOCK_AGAIN_MINUTES),
        rule('wound_down', 'winding_down', 'end', 'soul', '>=', restored),
        rule('wound_down_unreadable', 'winding_down', 'end', 'soul', 'unreadable', None, UNREADABLE_SOUL_SECONDS),
    ]}}


def _from_custom(flow, bed, sleep):
    """A flow from the Custom page: each different spell in it becomes one in the list."""
    spells = []

    def listed(phase):
        spell = phase.spell
        if spell is None or 'rune' in phase.paused:
            return None
        entry = {'hotkey': spell.key, 'mana': spell.mana, 'every': spell.interval, 'makesRune': spell.makes_rune,
                 'soul': RUNE_SOUL if spell.makes_rune and 'soul' in phase.cast_needs else 0}
        for known in spells:
            if all(known[name] == value for name, value in entry.items()):
                return known['id']
        name = 'Sudden death' if spell.makes_rune else 'Alternate spell'
        same = sum(known['makesRune'] == spell.makes_rune for known in spells)
        spells.append({'id': f'spell{len(spells) + 1}', 'name': f'{name} {same + 1}' if same else name, **entry})
        return spells[-1]['id']

    phases = []
    for phase in flow.phases:
        raw = {'id': phase.id, 'label': phase.label, 'spell': listed(phase),
               'ring': 'alone' if 'ring' in phase.paused else phase.ring, 'boots': phase.boots,
               'paused': [name for name in phase.paused if name not in ('ring', 'rune')]}
        if phase.min_stay_seconds:
            raw['minStay'] = phase.min_stay_seconds
        if phase.task:
            raw['job'] = phase.task
        if phase.ends_session:
            raw.update(job='end', bed=bed, sleep=sleep)
        phases.append(raw)
    rules = [{'id': f'rule{number}', 'from': t.source, 'to': t.target, 'when': [
        {'sensor': c.sensor, 'op': c.op, 'value': c.value, **({'forSeconds': c.for_seconds} if c.for_seconds else {})}
        for c in t.when]} for number, t in enumerate(flow.transitions, 1)]
    return {'spells': spells, 'flow': {'initial': flow.initial, 'phases': phases, 'rules': rules}}

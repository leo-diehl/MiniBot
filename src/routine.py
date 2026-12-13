"""The routine: the spells and the flow the bot runs, as the interface edits them.

    {'spells': [...], 'flow': {'initial', 'phases', 'rules'}, 'own': [...]}

A phase is a list of blocks: {'id', 'label', 'blocks': [{'kind': 'cast', 'spell': 'sd'}, {'kind': 'food'}, ...]}.
What a phase has no block for does not happen in it: nothing is cast, the ring
and the boots are left alone, nothing is eaten. BLOCKS lists the kinds. 'own' are
the blocks the user made: a hotkey to press when something is true, an equipment
slot to keep filled, or a notification to your phone; a phase refers to them as it does to spells. This
is what web/src/model/flow.ts calls Spell and Flow, with the same names, and
"routine" in setup.json. There is one flow: switches and quick choices edit it,
and a part that is not wanted is kept but off. to_flow() turns it into what
FlowEngine runs. carry_over() makes the first one from the settings of older
versions, so nobody has to set their spells and phases up again.

tests/shared/flows.json holds examples that this file and the interface must
both decide the same way.
"""

from dataclasses import replace
import re

from src.activities import SIMPLE_BLOCKS
from src.flow import ANY, BACK, RING_POLICIES, Flow, FlowError, Phase, Spell, Transition, from_dict, problems
from src.sensors import FLAG_OPS, NUMBER_OPS, SENSORS, UNREADABLE, Condition, condition_problem

RUNE_SOUL = 5                   # what one sudden death cast uses
RUNES_PER_CAST = 3              # and what it makes
RUNE_MARKS = {'rest', 'out_of_blanks'}     # no reason to rest for soul or to fetch blanks when nothing is cast
UNREADABLE_SOUL_SECONDS = 600   # end the session anyway if soul stays unreadable this long
NOT_WHILE_RESTOCKING = ('dance', 'chat')   # they type, or could cover the containers
OPTIONAL = SIMPLE_BLOCKS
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
    'wrote': ('someone wrote to you', None),
    'not_answered': ('nobody answered', None),
    'talk_over': ('the conversation is over', None),
    'not_heard': ("Local Chat can't be read", None),
}
# What a usual phase says when it has no spell.
IDLE_NOTES = {'low_soul': 'waiting for soul', 'restocking': 'moving runes', 'no_blanks': 'out of blank runes',
              'winding_down': 'waiting for soul', 'talking': 'someone is talking to you'}


# --- running it -------------------------------------------------------------

def _spell(spell):
    if spell is None:
        return None
    mana = spell.get('mana') or None
    every = None if mana else spell.get('every') or None
    return Spell(spell['hotkey'], spell['makesRune'], mana=mana, interval=every,
                 interval_max=spell.get('everyMax') if every else None)


def _phase(raw, spells, own):
    blocks = {block['kind']: block for block in raw['blocks']}
    mine = tuple((block['own'] if block['own'] in own else '', block.get('keep', 'on')) for block in raw['blocks'] if block['kind'] in OWN_KINDS)
    if 'cast' in blocks and blocks['cast'].get('spell') not in spells:
        spell, uses_soul = Spell(''), False         # deleted, or not chosen yet: the empty hotkey is reported as a problem
    else:
        found = spells.get(blocks['cast']['spell']) if 'cast' in blocks else None
        spell, uses_soul = _spell(found), bool(found and found['soul'])
    end = blocks.get('end')
    return Phase(raw['id'], raw['label'], spell, cast_needs=('soul',) if uses_soul else (),
                 ring=blocks['ring']['keep'] if 'ring' in blocks else 'with_runes',
                 boots=blocks['boots']['keep'] if 'boots' in blocks else 'on' if end else 'alone',
                 task='restock' if 'restock' in blocks else None,
                 paused=() if end else tuple(kind for kind in OPTIONAL + ('ring',) if kind not in blocks),
                 own=mine, min_stay_seconds=raw.get('minStay') or 0, own_rules=bool(raw.get('ownRules')), ends_session=end is not None,
                 bed=bool(end and end.get('bed')), sleep=bool(end and end.get('sleep')), usual=bool(raw.get('mark')),
                 **({'idle_note': IDLE_NOTES[raw['mark']]} if raw.get('mark') in IDLE_NOTES else {}))


def to_flow(data, on=None):
    """The flow to run or to check. `on`: the features that are on and set up; None checks it with everything on.

    A rule that needs a feature that is off is never taken.
    """
    spells = {spell['id']: spell for spell in data['spells']}
    own = {item['id'] for item in data.get('own', ())}
    phases = tuple(_phase(raw, spells, own) for raw in data['flow']['phases'])
    restocking = {phase.id for phase in phases if phase.task == 'restock'}
    transitions = []
    for raw in data['flow']['rules']:
        when = tuple(Condition(c['sensor'], c['op'], c.get('value'), c.get('forSeconds') or 0) for c in raw['when'])
        needs = {SENSORS[c.sensor].needs for c in when if c.sensor in SENSORS} - {None}
        skipped = on is not None and (
            needs - set(on) or 'restock' not in on and raw['to'] in restocking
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
            waiting += [t.target for t in replace(flow, transitions=transitions).exits(phase_id) if t.target != BACK]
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
PHASE = {'id': TEXT, 'label': TEXT, 'blocks': (list,), 'mark': TEXT, 'minStay': NUMBER, 'ownRules': FLAG}
OWN_KINDS = ('press', 'slot', 'notify')
OWN = {'id': TEXT, 'name': TEXT, 'kind': TEXT, 'hotkey': TEXT, 'offHotkey': TEXT, 'when': (list,), 'every': NUMBER, 'off': FLAG,
       'text': TEXT, 'urgent': FLAG}
# The kinds of blocks a phase can have, and what there is to choose for each.
BLOCKS = {
    'cast': {'spell': (str, type(None))},
    'ring': {'keep': RING_POLICIES},
    'boots': {'keep': ('on', 'off')},
    **{kind: {} for kind in OPTIONAL},
    'restock': {},
    'press': {'own': TEXT},
    'slot': {'own': TEXT, 'keep': ('on', 'off')},
    'notify': {'own': TEXT},
    'end': {'bed': FLAG, 'sleep': FLAG},
}
RULE = {'id': TEXT, 'from': TEXT, 'to': (str, type(None)), 'when': (list,), 'mark': TEXT, 'off': FLAG}
CONDITION = {'sensor': TEXT, 'op': TEXT, 'value': (int, float, bool, type(None)), 'forSeconds': NUMBER}
NEEDED = {'id', 'name', 'hotkey', 'mana', 'every', 'soul', 'makesRune', 'label', 'blocks', 'spell', 'keep', 'own', 'kind',
          'from', 'to', 'when', 'sensor', 'op'}


def check_own(own):
    for item in _listed(own, OWN, 'own block'):
        if item['kind'] not in OWN_KINDS or not re.fullmatch(r'\w{1,40}', item['id'], re.ASCII):     # it names a file
            raise FlowError(f"unknown own block {item['id']!r}")
        for c in _listed(item['when'], CONDITION, 'condition'):
            if c['sensor'] not in SENSORS or c['op'] not in (*FLAG_OPS, *NUMBER_OPS, UNREADABLE) or c.get('forSeconds'):
                raise FlowError(f"{item['name']}: unknown condition")
    if len({item['id'] for item in own}) < len(own):
        raise FlowError('two own blocks with one id')
    return own


def own_problem(item, on):
    """What is missing before this block can run, in words, or None. `on`: the features that are on."""
    if item['kind'] == 'slot':
        return None
    if item['kind'] == 'notify' and not (item.get('text') or '').strip():
        return 'write what it says'
    if item['kind'] == 'press' and not item['when'] and not item.get('every'):
        return 'say when to press it'
    for c in item['when']:
        sensor = SENSORS[c['sensor']]
        problem = condition_problem(Condition(c['sensor'], c['op'], c.get('value')))
        if problem:
            return problem
        if sensor.needs and sensor.needs not in on:
            return f'{sensor.label} is not known while that activity is off'
    return None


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


def _check_blocks(blocks):
    kinds = [block.get('kind') if isinstance(block, dict) else None for block in blocks]
    for kind, block in zip(kinds, blocks):
        if kind not in BLOCKS:
            raise FlowError(f'unknown block {kind!r}')
        words = {name: allowed for name, allowed in BLOCKS[kind].items() if isinstance(allowed[0], str)}
        _shaped({name: value for name, value in block.items() if name != 'kind'},
                {name: TEXT if name in words else allowed for name, allowed in BLOCKS[kind].items()}, f'block {kind}')
        for name, allowed in words.items():
            if block[name] not in allowed:
                raise FlowError(f'block {kind}: unknown choice {block[name]!r}')
    if len({(kind, block.get('own')) for kind, block in zip(kinds, blocks)}) < len(kinds):
        raise FlowError('a phase has the same block twice')
    if 'end' in kinds and set(kinds) - {'end', 'notify'}:
        raise FlowError('nothing else runs in a phase that ends the session')


def check_flow(flow):
    """FlowError if this is not a flow at all. An unfinished one is fine: Start lists what it misses."""
    if not isinstance(flow, dict) or set(flow) != {'initial', 'phases', 'rules'} or not isinstance(flow['initial'], str):
        raise FlowError('not a flow')
    for phase in _listed(flow['phases'], PHASE, 'phase'):
        _check_blocks(phase['blocks'])
    for rule in _listed(flow['rules'], RULE, 'rule'):
        _listed(rule['when'], CONDITION, 'condition')
    return flow


def check_spells(spells):
    return _listed(spells, SPELL, 'spell')


# --- from the settings of older versions -----------------------------------

def with_blocks(flow):
    """A flow as version 2.0 saved it, where a phase was a form with fixed fields; as it is if it has blocks already."""
    return {**flow, 'phases': [phase if 'blocks' in phase else _with_blocks(phase) for phase in flow['phases']]}


def _with_blocks(phase):
    if phase.get('job') == 'end':
        blocks = [{'kind': 'end', **{name: True for name in ('bed', 'sleep') if phase.get(name)}}]
    else:
        blocks = [{'kind': 'restock'}] if phase.get('job') else []
        if phase.get('spell'):
            blocks.append({'kind': 'cast', 'spell': phase['spell']})
        if phase['ring'] != 'alone':
            blocks.append({'kind': 'ring', 'keep': phase['ring']})
        blocks.append({'kind': 'boots', 'keep': phase['boots']})
        blocks += [{'kind': kind} for kind in OPTIONAL if kind not in phase['paused']]
    return {**{name: phase[name] for name in ('id', 'label', 'mark', 'minStay') if name in phase}, 'blocks': blocks}


def carry_over(values):
    """{'spells', 'flow'} that do what these settings did.

    Two things differ on purpose: a spell that uses no soul goes on while soul
    cannot be read, and "Stop runes and rings" at low soul became just waiting.
    """
    if values.get('flow') is not None:
        found = _from_custom(from_dict(values['flow']), bool(values.get('bed_training_enabled')),
                             bool(values.get('timer_sleep_enabled')))
    else:
        found = _from_cards(values)
    return {'spells': found['spells'], 'flow': with_blocks(found['flow'])}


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
        phase('restocking', 'Restocking', job='restock', paused=list(NOT_WHILE_RESTOCKING)),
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

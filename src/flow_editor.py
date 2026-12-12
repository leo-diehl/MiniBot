"""Edit a flow step by step. No Tk here: the Flow page calls these and redraws.

A draft is the saved JSON form of a flow (see src/flow.py) and may be
unfinished: an empty number stays an empty text and shows up in problems().
Phase ids never change or show in the app; people only see labels.
"""

import re
from copy import deepcopy

from src.flow import ANY, PAUSABLE, SENSORS, UNREADABLE, FlowError, from_dict, parse, to_dict

UNDO_STEPS = 100
SENSOR_NAMES = {name: sensor.label[:1].upper() + sensor.label[1:] for name, sensor in SENSORS.items()}
NUMBER_TESTS = {'is below': ('<', None), 'is at least': ('>=', None)}
UNREADABLE_TEST = {'cannot be read': (UNREADABLE, None)}
FLAG_TESTS = {'yes': ('is', True), 'no': ('is', False)}
SPELL_MODES = {'none': 'No spell', 'mana': 'Cast when mana reaches', 'interval': 'Cast every (seconds)'}
RING_NAMES = {'with_runes': 'On while making runes', 'on': 'Always on', 'off': 'Off'}
BOOTS_NAMES = {'on': 'On', 'off': 'Off'}
FEATURE_LABELS = {'food': 'Food', 'ring': 'Rings', 'rune': 'Runes', 'fish': 'Fishing', 'tab': 'Tab switching',
                  'dance': 'Turns', 'chat': 'Text'}


def tests_for(sensor):
    """{what the menu says: (op, fixed value)} for one sensor."""
    if SENSORS[sensor].kind == 'flag':
        return FLAG_TESTS
    return {**NUMBER_TESTS, **UNREADABLE_TEST} if SENSORS[sensor].readable else NUMBER_TESTS


def test_name(condition):
    """The menu entry a condition corresponds to."""
    value = condition.get('value') if condition['op'] == 'is' else None
    return next((name for name, test in tests_for(condition['sensor']).items()
                 if test == (condition['op'], value)), '?')


def number(text):
    """What was typed: a number if it is one, else the text (problems() will name it)."""
    text = str(text).strip()
    return int(text) if re.fullmatch(r'[0-9]+', text) else text


class FlowDraft:
    def __init__(self, data):
        """`data`: a saved draft or flow. Raises FlowError if it is not a flow at all."""
        self.data = deepcopy(data)
        self._check()
        self._undo = []
        self._last_edit = None

    @classmethod
    def from_flow(cls, flow):
        return cls(to_dict(flow))

    def _check(self):
        flow = parse(self.data)
        unknown = sorted({c.sensor for t in flow.transitions for c in t.when} - set(SENSORS))
        if unknown:
            raise FlowError(f"unknown sensor {', '.join(unknown)}")

    def flow(self):
        return parse(self.data)

    def problems(self):
        try:
            from_dict(self.data)
        except FlowError as exc:
            return exc.problems
        return []

    # --- looking things up

    @property
    def phases(self):
        return self.data['phases']

    @property
    def transitions(self):
        return self.data['transitions']

    def phase(self, phase_id):
        return next((phase for phase in self.phases if phase['id'] == phase_id), None)

    def names(self):
        """{phase id: label}, made unique so a menu entry always means one phase."""
        names = {}
        for phase in self.phases:
            base = name = phase['label'].strip() or 'Unnamed'
            copy = 2
            while name in names.values():
                name, copy = f'{base} ({copy})', copy + 1
            names[phase['id']] = name
        return names

    def rules(self, source):
        """[(index, transition)] leaving one phase (or ANY), in the order they are tried."""
        return [(i, t) for i, t in enumerate(self.transitions) if t['from'] == source]

    def targets(self, source):
        """{phase id: name} a rule from `source` may lead to."""
        return {phase_id: name for phase_id, name in self.names().items() if phase_id != source}

    def spell_mode(self, phase_id):
        spell = self.phase(phase_id).get('spell')
        return 'none' if not spell else 'mana' if 'mana' in spell else 'interval'

    # --- undo

    def _changing(self, edit=None):
        """Remember the state before a change. Typing in one field is one step."""
        if edit is None or edit != self._last_edit:
            self._undo = (self._undo + [deepcopy(self.data)])[-UNDO_STEPS:]
        self._last_edit = edit

    @property
    def can_undo(self):
        return bool(self._undo)

    def undo(self):
        if self._undo:
            self.data = self._undo.pop()
            self._last_edit = None

    def replace(self, flow):
        """Start over from another flow; undo brings the old one back."""
        self._changing()
        self.data = to_dict(flow)

    # --- phases

    def _set(self, item, field, value, default):
        if value == default:
            item.pop(field, None)
        else:
            item[field] = value

    def add_phase(self):
        self._changing()
        ids, labels = {phase['id'] for phase in self.phases}, {phase['label'] for phase in self.phases}
        count = 1
        while f'phase_{count}' in ids:
            count += 1
        label, copy = 'New phase', 2
        while label in labels:
            label, copy = f'New phase {copy}', copy + 1
        # Before the ending, which reads best last.
        place = next((i for i, phase in enumerate(self.phases) if phase.get('ends_session')), len(self.phases))
        self.phases.insert(place, {'id': f'phase_{count}', 'label': label})
        return f'phase_{count}'

    def remove_phase(self, phase_id):
        """Also removes the rules to and from it. The first phase stays."""
        if phase_id == self.data['initial']:
            return
        self._changing()
        self.data['phases'] = [phase for phase in self.phases if phase['id'] != phase_id]
        self.data['transitions'] = [t for t in self.transitions if phase_id not in (t['from'], t['to'])]

    def set_label(self, phase_id, label):
        self._changing(('label', phase_id))
        self.phase(phase_id)['label'] = label

    def set_initial(self, phase_id):
        self._changing()
        self.data['initial'] = phase_id

    def set_ends_session(self, phase_id, ends):
        """An ending does nothing but log out: drop everything else it had."""
        self._changing()
        phase = self.phase(phase_id)
        if ends:
            label = phase['label']
            phase.clear()
            phase.update(id=phase_id, label=label, ends_session=True)
            self.data['transitions'] = [t for t in self.transitions if t['from'] != phase_id]
        else:
            phase.pop('ends_session', None)

    def set_ring(self, phase_id, policy):
        self._changing()
        self._set(self.phase(phase_id), 'ring', policy, 'with_runes')

    def set_task(self, phase_id, task):
        self._changing()
        self._set(self.phase(phase_id), 'task', task, None)

    def set_boots(self, phase_id, policy):
        self._changing()
        self._set(self.phase(phase_id), 'boots', policy, 'on')

    def set_paused(self, phase_id, feature, paused):
        self._changing()
        phase = self.phase(phase_id)
        chosen = set(phase.get('paused', ())) - {feature} | ({feature} if paused else set())
        self._set(phase, 'paused', [name for name in PAUSABLE if name in chosen], [])
        if not chosen:
            phase.pop('untick_paused', None)

    def set_untick(self, phase_id, untick):
        self._changing()
        self._set(self.phase(phase_id), 'untick_paused', untick, False)

    def set_needs_soul(self, phase_id, needed):
        self._changing()
        self._set(self.phase(phase_id), 'cast_needs', ['soul'] if needed else [], [])

    def set_min_stay(self, phase_id, text):
        self._changing(('min_stay', phase_id))
        self._set(self.phase(phase_id), 'min_stay_seconds', number(text) if str(text).strip() else 0, 0)

    def set_spell_mode(self, phase_id, mode):
        if mode == self.spell_mode(phase_id):
            return
        self._changing()
        phase = self.phase(phase_id)
        if mode == 'none':
            phase.pop('spell', None)
            return
        spell = phase.setdefault('spell', {'key': ''})
        for field in ('mana', 'interval', 'interval_max'):
            spell.pop(field, None)
        spell[mode] = ''

    def set_spell(self, phase_id, field, value):
        """field: key, makes_rune, mana, interval or interval_max."""
        self._changing(('spell', phase_id, field) if field != 'makes_rune' else None)
        spell = self.phase(phase_id)['spell']
        if field == 'key':
            spell['key'] = value.strip()
        elif field == 'makes_rune':
            self._set(spell, 'makes_rune', value, True)
        elif field == 'interval_max' and not str(value).strip():
            spell.pop('interval_max', None)
        else:
            spell[field] = number(value)

    # --- rules

    def add_rule(self, source):
        targets = self.targets(source)
        if not targets:
            return
        self._changing()
        # No number yet: an unfinished rule is a named problem, never a running one.
        self.transitions.append({'from': source, 'to': next(iter(targets)),
                                 'when': [{'sensor': 'soul', 'op': '<', 'value': ''}]})

    def remove_rule(self, index):
        self._changing()
        del self.transitions[index]

    def move_rule_up(self, index):
        """Try this rule before the previous one of the same phase."""
        earlier = [i for i, _ in self.rules(self.transitions[index]['from']) if i < index]
        if earlier:
            self._changing()
            rules = self.transitions
            rules[earlier[-1]], rules[index] = rules[index], rules[earlier[-1]]

    def _meaning_changed(self, index):
        """The old wording and report kind described the old rule."""
        for field in ('reason', 'incident'):
            self.transitions[index].pop(field, None)

    def set_target(self, index, phase_id):
        self._changing()
        self.transitions[index]['to'] = phase_id
        self._meaning_changed(index)

    def add_condition(self, index):
        self._changing()
        self.transitions[index]['when'].append({'sensor': 'mana', 'op': '>=', 'value': ''})
        self._meaning_changed(index)

    def remove_condition(self, index, position):
        self._changing()
        del self.transitions[index]['when'][position]
        self._meaning_changed(index)

    def set_sensor(self, index, position, sensor):
        condition = self.transitions[index]['when'][position]
        if sensor == condition['sensor']:
            return
        self._changing()
        op, value = next(iter(tests_for(sensor).values()))
        condition.clear()
        condition.update(sensor=sensor, op=op, value='' if value is None else value)
        self._meaning_changed(index)

    def set_test(self, index, position, name):
        condition = self.transitions[index]['when'][position]
        op, fixed = tests_for(condition['sensor'])[name]
        if name == test_name(condition):
            return
        self._changing()
        condition['op'] = op
        if op == UNREADABLE:
            condition.pop('value', None)
        elif fixed is not None:
            condition['value'] = fixed
        else:
            condition.setdefault('value', '')
        self._meaning_changed(index)

    def set_value(self, index, position, text):
        self._changing(('value', index, position))
        self.transitions[index]['when'][position]['value'] = number(text)

    def set_duration(self, index, position, text):
        self._changing(('duration', index, position))
        self._set(self.transitions[index]['when'][position], 'for_seconds', number(text) if str(text).strip() else 0, 0)
        self._meaning_changed(index)


# --- in words

def describe_phase(phase):
    """One line: what the bot does in this phase (a src.flow.Phase)."""
    if phase.ends_session:
        return 'Logs out and ends the session'
    spell = phase.spell
    parts = []
    if 'rune' in phase.paused:
        pass                    # named with the pauses below
    elif spell is None:
        parts.append('No spell')
    else:
        key = spell.key or '(no hotkey)'
        if spell.mana is not None:
            parts.append(f"Casts {key} at {spell.mana or '…'} mana")
        else:
            longest = f'–{spell.interval_max}' if spell.interval_max else ''
            parts.append(f"Casts {key} every {spell.interval or '…'}{longest} s")
        if not spell.makes_rune:
            parts[-1] += ' (not a rune)'
    if phase.task == 'restock':
        parts.append('restocks runes')
    if 'ring' not in phase.paused:
        parts.append({'with_runes': 'ring on while making runes', 'on': 'ring always on', 'off': 'ring off'}
                     .get(phase.ring, phase.ring))
    if phase.boots == 'off':
        parts.append('soft boots off')
    if phase.paused:
        names = ', '.join(FEATURE_LABELS.get(name, name).lower() for name in phase.paused)
        parts.append(f"{'turns off' if phase.untick_paused else 'pauses'} {names}")
    text = ' · '.join(parts)
    return text[:1].upper() + text[1:]


def describe_rule(transition, names):
    """'→ Low soul when soul < 5' (a src.flow.Transition)."""
    when = ' and '.join(condition.describe() for condition in transition.when) or '…'
    return f'→ {names.get(transition.target, transition.target)} when {when}'

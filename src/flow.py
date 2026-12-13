"""The bot's routine as data: phases, and the conditions that move between them.

A phase says what the bot does (which spell, ring on or off, what is paused).
A transition says when to leave it. This module only decides; it never reads
the screen or sends input. BotRunner feeds it readings and acts on the phase.

The focus and chat-draft guards and the relog run outside the
flow, above every phase: no flow can pause them.

Readings are a dict {sensor: value} with three cases, because a failed read
must never look like a low number:
    a value        the sensor was read
    None           it was read and could not be understood ("unreadable")
    key missing    nobody looked (logged out, just entered the phase)
Only an explicit "unreadable" condition can fire on None. Nothing fires on a
missing sensor.
"""

from dataclasses import dataclass, field, fields

VERSION = 1
REMOVED = ('fish', 'tab')    # activities older flows may still pause
ANY = '*'               # a transition from every phase
UNREADABLE = 'unreadable'
NUMBER_OPS, FLAG_OPS = ('<', '>='), ('is',)
RING_POLICIES = ('with_runes', 'on', 'off')
BOOTS_POLICIES = ('on', 'off')
TASKS = ('restock',)     # jobs a phase does until they are done or failed
PAUSABLE = ('food', 'ring', 'rune', 'dance', 'chat')


class FlowError(ValueError):
    """The flow cannot be used; .problems has each reason, str() all of them."""

    def __init__(self, *problems):
        super().__init__('; '.join(problems))
        self.problems = list(problems)


def _plain(value):
    """A number as people write it; '…' for a field that is not filled in yet."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return '…'
    return str(int(value)) if value == int(value) else f'{value:.1f}'


def _lasting(seconds):
    if not seconds:
        return ''
    if _is_number(seconds) and seconds >= 60 and seconds % 60 == 0:
        return f' for {_plain(seconds / 60)} min'
    return f' for {_plain(seconds)} s'


@dataclass(frozen=True)
class Sensor:
    label: str
    kind: str = 'number'        # 'number' or 'flag'
    readable: bool = False      # comes from the screen, so it can be unreadable
    negative: str = ''          # how a flag that is off reads


SENSORS = {
    'soul': Sensor('soul', readable=True),
    'mana': Sensor('mana', readable=True),
    'capacity': Sensor('free capacity', readable=True),
    'blanks': Sensor('blank runes', readable=True),
    'finished_runes': Sensor('finished runes', readable=True),
    'restocked': Sensor('restocked', kind='flag', negative='not restocked yet'),
    'restock_failed': Sensor('restocking failed', kind='flag', negative='restocking has not failed'),
    'boots_worn': Sensor('boots worn out', kind='flag', negative='boots not worn out'),
    'boots_out': Sensor('out of soft boots', kind='flag', negative='soft boots left'),
    'session_minutes': Sensor('session minutes'),
    'phase_minutes': Sensor('minutes in this phase'),
    'minutes_since_rune': Sensor('minutes since a rune'),
}

# These describe the phase they were read in, not the next one.
PHASE_SENSORS = {'phase_minutes', 'restocked', 'restock_failed'}


@dataclass(frozen=True)
class Condition:
    sensor: str
    op: str
    value: object = None
    for_seconds: float = 0      # must stay true this long

    def check(self, readings):
        """True, False, or None when unknown."""
        if self.sensor not in readings:
            return None
        reading = readings[self.sensor]
        if self.op == UNREADABLE:
            return reading is None
        if reading is None:
            return None
        if self.op == '<':
            return reading < self.value
        if self.op == '>=':
            return reading >= self.value
        return bool(reading) == self.value

    def describe(self, readings=None):
        """'soul 143/200' with a reading, 'soul ≥ 200' without one."""
        label = SENSORS[self.sensor].label
        lasting = _lasting(self.for_seconds)
        if self.op == UNREADABLE:
            return f'{label} unreadable{lasting}'
        if self.op == 'is':
            return f'{label if self.value else SENSORS[self.sensor].negative}{lasting}'
        reading = (readings or {}).get(self.sensor)
        if reading is not None and self.op == '>=':
            return f'{label} {int(reading)}/{_plain(self.value)}{lasting}'
        return f"{label} {'≥' if self.op == '>=' else '<'} {_plain(self.value)}{lasting}"


@dataclass(frozen=True)
class Spell:
    key: str
    makes_rune: bool = True     # a ring "with_runes" stays on only for these
    mana: int = None            # cast whenever this much mana is available...
    interval: int = None        # ...or, without mana, every `interval` seconds
    interval_max: int = None    # random up to this


@dataclass(frozen=True)
class Phase:
    id: str
    label: str
    spell: Spell = None
    idle_note: str = 'no spell in this phase'   # shown when there is no spell
    cast_needs: tuple = ()      # sensors that must be readable to cast
    ring: str = 'with_runes'    # 'with_runes', 'on' or 'off'
    boots: str = 'on'           # soft boots: 'off' saves their charges; 'on' fills an empty slot
    task: str = None            # a job from TASKS; leave with a rule on how it went
    paused: tuple = ()          # features that do not run in this phase
    untick_paused: bool = False  # also turn their switches off, until the user is back
    min_stay_seconds: float = 0  # against flip-flopping; never delays the end
    ends_session: bool = False
    bed: bool = False           # an ending: train in bed instead of a plain logout
    sleep: bool = False         # an ending: then put the Mac to sleep
    usual: bool = False         # part of the usual routine: may be unused, a quick choice can lead past it


@dataclass(frozen=True)
class Transition:
    source: str                 # a phase id, or ANY
    target: str
    when: tuple                 # Conditions, all true; "or" is a second transition
    reason: str = ''
    incident: str = None        # kind of incident report to write, if any
    off: bool = False           # kept in the flow, but never taken


@dataclass(frozen=True)
class Flow:
    """The first transition whose conditions hold wins: those from any phase first, then in order."""
    initial: str
    phases: tuple
    transitions: tuple = ()

    def phase(self, phase_id):
        return next((phase for phase in self.phases if phase.id == phase_id), None)

    def exits(self, phase_id):
        phase = self.phase(phase_id)
        if phase is None or phase.ends_session:
            return ()
        return tuple(t for source in (ANY, phase_id) for t in self.transitions
                     if t.source == source and t.target != phase_id and not t.off)

    def sensors(self, phase_id):
        """What has to be read while in this phase."""
        phase = self.phase(phase_id)
        return {c.sensor for t in self.exits(phase_id) for c in t.when} | set(phase.cast_needs if phase else ())

    @property
    def uses_mana(self):
        return (any(phase.spell and phase.spell.mana is not None for phase in self.phases)
                or any(c.sensor == 'mana' for t in self.transitions for c in t.when))


# --- validation -------------------------------------------------------------

def _is_number(value, minimum=0):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value >= minimum


def _condition_problem(condition):
    sensor = SENSORS.get(condition.sensor) if isinstance(condition.sensor, str) else None
    if sensor is None:
        return f'unknown sensor {condition.sensor!r}'
    if not _is_number(condition.for_seconds):
        return f'{sensor.label}: the duration must be a number of seconds'
    if condition.op == UNREADABLE:
        return None if sensor.readable else f'{sensor.label} is never unreadable'
    if condition.op not in (FLAG_OPS if sensor.kind == 'flag' else NUMBER_OPS):
        return f'{sensor.label} cannot be compared with {condition.op!r}'
    if sensor.kind == 'flag':
        return None if isinstance(condition.value, bool) else f'{sensor.label} is either true or false'
    return None if _is_number(condition.value) else f'{sensor.label} needs a number'


def _phase_problems(phase):
    if phase.ring not in RING_POLICIES:
        yield f'unknown ring choice {phase.ring!r}'
    if phase.boots not in BOOTS_POLICIES:
        yield f'unknown boots choice {phase.boots!r}'
    if phase.task is not None and phase.task not in TASKS:
        yield f'unknown task {phase.task!r}'
    for feature in phase.paused:
        if feature not in PAUSABLE:
            yield f'{feature!r} cannot be paused'
    for sensor in phase.cast_needs:
        if sensor not in SENSORS or not SENSORS[sensor].readable:
            yield f'casting cannot depend on reading {sensor!r}'
    if not _is_number(phase.min_stay_seconds):
        yield 'the minimum stay must be a number of seconds'
    spell = phase.spell
    if spell is None:
        return
    if not isinstance(spell.key, str) or not spell.key.strip():
        yield 'the spell has no hotkey'
    if (spell.mana is None) == (spell.interval is None):
        yield 'the spell needs either a mana cost or an interval'
    for name in ('mana', 'interval', 'interval_max'):
        if getattr(spell, name) is not None and not _is_number(getattr(spell, name), 1):
            yield f"the spell's {name.replace('_', ' ')} must be a number above 0"
            return
    if spell.interval_max is not None and spell.interval_max < (spell.interval or 0):
        yield "the spell's maximum interval must be at least the interval"


def _can_both_hold(first, second):
    """Both sets of conditions true for one and the same reading of one sensor?"""
    conditions = first + second
    sensors = {c.sensor for c in conditions}
    if len(sensors) != 1 or sensors & {'phase_minutes', 'minutes_since_rune'}:
        return False            # time moves on by itself; other sensors are independent
    if any(c.op == UNREADABLE for c in conditions):
        return all(c.op == UNREADABLE for c in conditions)
    if any(c.op == 'is' for c in conditions):
        return len({c.value for c in conditions}) == 1
    low = max((c.value for c in conditions if c.op == '>='), default=0)
    high = min((c.value for c in conditions if c.op == '<'), default=float('inf'))
    return low < high


def problems(flow):
    """Everything wrong with a flow, in words for the user; empty when it can run."""
    found = []
    ids = [phase.id for phase in flow.phases]
    labels = [phase.label.strip() for phase in flow.phases]
    names = {ANY: 'Any phase', **{phase.id: phase.label for phase in flow.phases}}
    for used in (ids, labels):
        found += [f'two phases are called {name!r}' for name in sorted({name for name in used if name and used.count(name) > 1})
                  if f'two phases are called {name!r}' not in found]
    if '' in labels:
        found.append('a phase has no name')
    for phase in flow.phases:
        found += [f'{phase.label}: {problem}' for problem in _phase_problems(phase)]
    initial = flow.phase(flow.initial)
    if initial is None:
        found.append(f'the first phase {flow.initial!r} does not exist')
    elif initial.ends_session:
        found.append('the first phase cannot end the session')
    for t in flow.transitions:
        name = f'{names.get(t.source, t.source)} → {names.get(t.target, t.target)}'
        if t.source != ANY and t.source not in ids:
            found.append(f'{name}: phase {t.source!r} does not exist')
        elif t.source != ANY and flow.phase(t.source).ends_session:
            found.append(f'{name}: nothing follows the end of the session')
        if t.target not in ids:
            found.append(f'{name}: phase {t.target!r} does not exist')
        if t.source == t.target:
            found.append(f'{name}: leads back to itself')
        if not t.when:
            found.append(f'{name}: has no condition')
        found += [f'{name}: {problem}' for problem in map(_condition_problem, t.when) if problem]
    if found:
        return found            # the checks below need a well-formed flow

    reached, waiting = set(), [flow.initial]
    while waiting:
        phase_id = waiting.pop()
        if phase_id not in reached:
            reached.add(phase_id)
            if not flow.phase(phase_id).ends_session:
                waiting += [t.target for t in flow.transitions if t.source in (ANY, phase_id)]
    found += [f'{phase.label}: no transition leads here' for phase in flow.phases
              if phase.id not in reached and not phase.usual]
    for i, first in enumerate(flow.phases):
        for second in flow.phases[i + 1:]:
            there = [t for t in flow.exits(first.id) if t.target == second.id]
            back = [t for t in flow.exits(second.id) if t.target == first.id]
            if any(_can_both_hold(a.when, b.when) for a in there for b in back):
                found.append(f'{first.label} ⇄ {second.label}: both directions can be true at once, '
                             f'so the bot would switch back and forth')
    return found


# --- JSON form (setup.json) -------------------------------------------------

def _compact(item, skip=()):
    """Only the fields that differ from their default."""
    result = {}
    for f in fields(item):
        value = getattr(item, f.name)
        if f.name not in skip and value != f.default:
            result[f.name] = list(value) if isinstance(value, tuple) else value
    return result


def to_dict(flow):
    phases = []
    for phase in flow.phases:
        data = _compact(phase, skip=('spell',))
        if phase.spell:
            data['spell'] = _compact(phase.spell)
        phases.append(data)
    transitions = []
    for t in flow.transitions:
        data = {'from': t.source, 'to': t.target, 'when': [_compact(c) for c in t.when]}
        transitions.append({**data, **_compact(t, skip=('source', 'target', 'when'))})
    return {'version': VERSION, 'initial': flow.initial, 'phases': phases, 'transitions': transitions}


def _build(kind, data, what):
    if not isinstance(data, dict):
        raise FlowError(f'{what}: expected named values, got {data!r}')
    unknown = sorted(set(data) - {f.name for f in fields(kind)})
    if unknown:
        raise FlowError(f"{what}: unknown {', '.join(unknown)}")
    try:
        return kind(**data)
    except TypeError as exc:    # a required field is missing
        raise FlowError(f'{what}: {exc}') from None


def _items(data, key, what):
    value = data.get(key, [])
    if not isinstance(value, (list, tuple)):
        raise FlowError(f'{what}: {key} must be a list')
    return tuple(value)


def _typed(item, what, **types):
    for name, kind in types.items():
        if not isinstance(getattr(item, name), kind):
            raise FlowError(f'{what}: {name} has the wrong type')
    return item


def from_dict(data):
    """The flow in `data`; raises FlowError with every problem when it cannot run."""
    flow = parse(data)
    found = problems(flow)
    if found:
        raise FlowError(*found)
    return flow


def parse(data):
    """The flow in `data` even if it cannot run yet (a draft); FlowError if it is not a flow at all."""
    if not isinstance(data, dict):
        raise FlowError('the flow must be an object')
    if data.get('version') != VERSION:
        raise FlowError(f"flow version {data.get('version')!r} is not supported (expected {VERSION})")
    unknown = sorted(set(data) - {'version', 'initial', 'phases', 'transitions'})
    if unknown:
        raise FlowError(f"unknown {', '.join(unknown)}")
    phases, transitions = [], []
    for number, raw in enumerate(_items(data, 'phases', 'flow'), 1):
        what = f'phase {number}'
        if not isinstance(raw, dict):
            raise FlowError(f'{what}: expected named values, got {raw!r}')
        raw = dict(raw)
        for name in ('cast_needs', 'paused'):
            raw[name] = _items(raw, name, what)
            if not all(isinstance(value, str) for value in raw[name]):
                raise FlowError(f'{what}: {name} must list names')
        raw['paused'] = tuple(name for name in raw['paused'] if name not in REMOVED)
        if raw.get('spell') is not None:
            raw['spell'] = _typed(_build(Spell, raw['spell'], f'{what} spell'), f'{what} spell', makes_rune=bool)
        phases.append(_typed(_build(Phase, raw, what), what, id=str, label=str, idle_note=str, ring=str, boots=str,
                             task=(str, type(None)), untick_paused=bool, ends_session=bool, bed=bool, sleep=bool, usual=bool))
    for number, raw in enumerate(_items(data, 'transitions', 'flow'), 1):
        what = f'transition {number}'
        if not isinstance(raw, dict) or not {'from', 'to'} <= set(raw):
            raise FlowError(f'{what}: needs "from" and "to"')
        raw = dict(raw)
        raw.update(source=raw.pop('from'), target=raw.pop('to'),
                   when=tuple(_typed(_build(Condition, c, what), what, sensor=str, op=str)
                              for c in _items(raw, 'when', what)))
        transitions.append(_typed(_build(Transition, raw, what), what, source=str, target=str, reason=str,
                                  incident=(str, type(None)), off=bool))
    return Flow(data.get('initial'), tuple(phases), tuple(transitions))


# --- running it -------------------------------------------------------------

@dataclass(frozen=True)
class Change:
    source: Phase
    target: Phase
    reason: str
    transition: Transition = field(default=None, compare=False)   # None: the flow itself was edited


class FlowEngine:
    """Where in the flow the session is. step() moves it and returns the changes."""

    def __init__(self, flow, now):
        self.flow = flow
        self.last_change = None
        self._enter(flow.phase(flow.initial), now)

    def _enter(self, phase, now):
        self.phase = phase
        self.entered_at = now
        self._true_since = {}

    def replace(self, flow, now):
        """Use an edited flow. Stay in the phase if it still exists, else start over."""
        if flow == self.flow:
            return None
        source, self.flow = self.phase, flow
        same = flow.phase(source.id)
        if same is not None:
            self.phase = same
            return None
        self._enter(flow.phase(flow.initial), now)
        self.last_change = Change(source, self.phase, 'settings changed')
        return self.last_change

    @property
    def holding(self):
        """{condition: since when it holds}, for those that were looked at."""
        return dict(self._true_since)

    def restart_holds(self):
        """"For N seconds" counts from zero again (time logged out does not count)."""
        self._true_since = {}

    def _holds(self, condition, readings, now):
        result = condition.check(readings)
        if result is False:
            self._true_since.pop(condition, None)
        if not result:
            return False        # unknown keeps a running count but never fires
        if not condition.for_seconds:
            return True
        return now - self._true_since.setdefault(condition, now) >= condition.for_seconds

    def step(self, readings, now):
        """Take every transition that is due; each phase is entered at most once per step."""
        changes, visited = [], {self.phase.id}
        while True:
            staying = now - self.entered_at < self.phase.min_stay_seconds
            due = None
            for t in self.flow.exits(self.phase.id):
                # Check every condition, so each one's "for N seconds" keeps counting.
                holds = all([self._holds(c, readings, now) for c in t.when])
                target = self.flow.phase(t.target)
                if (holds and due is None and t.target not in visited
                        and (target.ends_session or not staying)):
                    due = t
            if due is None:
                return changes
            source = self.phase
            reason = due.reason or ' and '.join(c.describe() for c in due.when)
            self._enter(self.flow.phase(due.target), now)
            visited.add(due.target)
            self.last_change = Change(source, self.phase, reason, due)
            changes.append(self.last_change)
            # The old phase's clock says nothing about the new one, and a number read
            # before the change may be out of date: the runner reads it again first.
            readings = {name: value for name, value in readings.items()
                        if name not in PHASE_SENSORS and not SENSORS[name].readable}

    def snapshot(self, readings, now):
        """What a Flow page needs: the phase, for how long, why, and what comes next."""
        return {
            'phase': self.phase.id, 'label': self.phase.label, 'seconds': round(now - self.entered_at, 1),
            'reason': self.last_change.reason if self.last_change else None,
            'exits': [{'to': t.target, 'label': self.flow.phase(t.target).label,
                       'when': ' and '.join(c.describe(readings) for c in t.when)}
                      for t in self.flow.exits(self.phase.id)],
        }

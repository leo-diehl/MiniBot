"""What the bot can know, and how it is compared: the one list for rules and activities.

Readings are a dict {sensor: value} with three cases, because a failed read
must never look like a low number:
    a value        the sensor was read
    None           it was read and could not be understood ("unreadable")
    key missing    nobody looked (logged out, just entered the phase)
Only an explicit "unreadable" condition can fire on None. Nothing fires on a
missing sensor.

A new sensor is one line in SENSORS, plus the place that looks at it. This module
only knows names and words; src/readings.py reads numbers off the screen.
"""

from dataclasses import dataclass

UNREADABLE = 'unreadable'
NUMBER_OPS, FLAG_OPS = ('<', '>='), ('is',)


def is_number(value, minimum=0):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value >= minimum


def _plain(value):
    """A number as people write it; '…' for a field that is not filled in yet."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return '…'
    return str(int(value)) if value == int(value) else f'{value:.1f}'


def _lasting(seconds):
    if not seconds:
        return ''
    if is_number(seconds) and seconds >= 60 and seconds % 60 == 0:
        return f' for {_plain(seconds / 60)} min'
    return f' for {_plain(seconds)} s'


@dataclass(frozen=True)
class Sensor:
    label: str
    group: str                  # where the interface lists it
    kind: str = 'number'        # 'number' or 'flag'
    readable: bool = False      # comes from the screen, so it can be unreadable
    negative: str = ''          # how a flag that is off reads
    needs: str = None           # the activity that looks at it: without that one nobody knows
    area: str = None            # the area on the screen it is read from
    of_phase: bool = False      # describes the phase it was read in, not the next one


SENSORS = {
    'mana': Sensor('mana', 'Readings', readable=True, area='mana'),
    'soul': Sensor('soul', 'Readings', readable=True, area='soul'),
    'capacity': Sensor('free capacity', 'Readings', readable=True, needs='restock', area='capacity'),
    'blanks': Sensor('blank runes', 'Readings', readable=True, needs='restock'),
    'finished_runes': Sensor('finished runes', 'Readings', readable=True, needs='restock'),
    'session_minutes': Sensor('session minutes', 'Time'),
    'phase_minutes': Sensor('minutes in this phase', 'Time', of_phase=True),
    'minutes_since_rune': Sensor('minutes since a rune', 'Time'),
    'session_runes': Sensor('runes made', 'Counts'),
    'phase_casts': Sensor('casts in this phase', 'Counts', of_phase=True),
    # What others write in the game.
    'written_to': Sensor('someone wrote to you', 'Chat', 'flag', negative='nobody waits for an answer', needs='listen'),
    'staff_wrote': Sensor('a gamemaster wrote', 'Chat', 'flag', negative='no gamemaster wrote', needs='listen'),
    'unanswered_minutes': Sensor('minutes without an answer', 'Chat', needs='listen'),
    'quiet_minutes': Sensor('minutes since the last message', 'Chat', needs='listen'),
    'chat_unheard': Sensor("Local Chat can't be read", 'Chat', 'flag', negative='Local Chat can be read', needs='listen'),
    # How the activities are doing.
    'casts_refused': Sensor('the game refuses casts', 'Trouble', 'flag', negative='the game takes casts', needs='rune'),
    'out_minutes': Sensor('minutes out of the game', 'Trouble', needs='relog'),
    'ring_failed': Sensor('no ring went on', 'Trouble', 'flag', negative='rings go on', needs='ring'),
    'food_out': Sensor('out of food', 'Trouble', 'flag', negative='food left', needs='food'),
    'boots_worn': Sensor('boots worn out', 'Boots', 'flag', negative='boots not worn out', needs='boots'),
    'boots_out': Sensor('out of soft boots', 'Boots', 'flag', negative='soft boots left', needs='boots'),
    # Known only while a phase restocks, so these need no activity of their own.
    'restocked': Sensor('restocked', 'Restocking', 'flag', negative='not restocked yet', of_phase=True),
    'restock_failed': Sensor('restocking failed', 'Restocking', 'flag', negative='restocking has not failed', of_phase=True),
}


def needing(activity):
    """The sensors only this activity can answer."""
    return {name for name, sensor in SENSORS.items() if sensor.needs == activity}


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


def condition_problem(condition):
    """What is wrong with a condition, in words for the user, or None."""
    sensor = SENSORS.get(condition.sensor) if isinstance(condition.sensor, str) else None
    if sensor is None:
        return f'unknown sensor {condition.sensor!r}'
    if not is_number(condition.for_seconds):
        return f'{sensor.label}: the duration must be a number of seconds'
    if condition.op == UNREADABLE:
        return None if sensor.readable else f'{sensor.label} is never unreadable'
    if condition.op not in (FLAG_OPS if sensor.kind == 'flag' else NUMBER_OPS):
        return f'{sensor.label} cannot be compared with {condition.op!r}'
    if sensor.kind == 'flag':
        return None if isinstance(condition.value, bool) else f'{sensor.label} is either true or false'
    return None if is_number(condition.value) else f'{sensor.label} needs a number'

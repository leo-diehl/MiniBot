"""What happened in a session, and where it stands now, as the web interface shows it.

The names are those of Session in web/src/model/session.ts; times are
milliseconds since 1970, as JavaScript counts them.
"""

import time

from src.flow import ANY
from src.sensors import Condition
from src.routine import RUNES_PER_CAST

EVENTS = 500                # a session of many days must not grow without end
CHAT = 200                  # messages kept, and how many of them the page gets every second
SHOWN = 50
AWAY = 'away'
# Incidents that belong to the routine: the change of phase already tells them.
EXPECTED = {'session_timer', 'boots_worn', 'out_of_blanks', 'flow_end', 'restock_failed'}


class SessionRecord:
    def __init__(self, phase, wall=time.time):
        self.wall = wall
        self.started_at = self._now()
        self.track = [self._segment(phase.id, phase.label)]
        self.events = []        # newest first
        self.chat = []          # what was written in the game, the newest last
        self.casts = self.runes = self.mana_spent = 0
        self.all_casts = 0      # also of spells that make no rune
        self.ended = None
        self.told('Session started')

    def _now(self):
        return round(self.wall() * 1000)

    def _segment(self, phase, label):
        return {'phase': phase, 'label': label, 'from': self._now(), 'to': None}

    def told(self, text, kind='info'):
        self.events.insert(0, {'at': self._now(), 'text': text, 'kind': kind})
        del self.events[EVENTS:]

    def wrote(self, message):
        """A Message of src/chat.py that counts, or your answer. Returns when."""
        at = self._now()
        self.chat.append({'at': at, 'name': message.name, 'text': message.text, 'mine': message.mine,
                          'private': message.kind in ('private', 'sent'), 'staff': message.staff})
        del self.chat[:-CHAT]
        return at

    def incident(self, text, kind):
        """The log line about it was usually written just before: mark that one."""
        if kind in EXPECTED:
            return
        last = self.events[0] if self.events else None
        if last and last['kind'] == 'info' and self._now() - last['at'] < 1000:
            last['kind'] = 'incident'
        else:
            self.told(text, 'incident')

    def _next(self, phase, label):
        self.track[-1]['to'] = self._now()
        self.track.append(self._segment(phase, label))

    def entered(self, change):
        self.told(f'{change.source.label} → {change.target.label}: {change.reason}', 'phase')
        if not change.target.ends_session:
            self._next(change.target.id, change.target.label)

    def in_game(self, in_game, phase):
        away = self.track[-1]['phase'] == AWAY
        if in_game and away:
            self._next(phase.id, phase.label)
        elif not in_game and not away:
            self._next(AWAY, 'Logged out')

    def cast(self, spell, mana):
        """A cast the game took."""
        self.mana_spent += mana or 0
        self.all_casts += 1
        if spell.makes_rune:
            self.casts += 1
            self.runes += RUNES_PER_CAST

    def end(self, title, character, bad=False):
        """The first reason counts: what comes after it is only the bot winding up."""
        if self.ended is None:
            self.track[-1]['to'] = self._now()
            self.ended = {'title': title, 'character': character, 'bad': bad}

    def end_by_user(self, runner):
        logged_in = runner.relogger is None or runner.relogger.in_game
        if self.ended is None:
            self.told(f'You stopped it in {runner.phase.label}')
        self.end('You stopped it', f"Your character is {'still logged in' if logged_in else 'logged out'}.")


def _held(runner, routine, at):
    """Since when each "for N seconds" condition of the routine holds, by the interface's own names."""
    since = runner.engine.holding
    held = {}
    for rule in routine['flow']['rules']:
        if rule['from'] not in (ANY, runner.phase.id):
            continue
        for number, c in enumerate(rule['when']):
            started = c.get('forSeconds') and since.get(
                Condition(c['sensor'], c['op'], c.get('value'), c['forSeconds']))
            if started:
                held[f"{rule['id']}:{number}"] = at(started)
    return held


def _trouble(runner, at, now):
    """The game refusing casts, until one is taken again."""
    if not runner.casting.casts.rounds:
        return None
    tries, spell, supplies = runner.casting.casts.rounds, runner.phase.spell, runner.restocking.supplies
    check = []
    if supplies is not None:
        if supplies.capacity is not None:
            full = supplies.capacity < 10
            check.append({'text': f'Free capacity is {supplies.capacity}.' + (' New runes may not fit.' if full else ''),
                          'suspect': full})
        if supplies.blanks is not None:
            check.append({'text': f'Blank runes: {supplies.blanks}', 'suspect': supplies.blanks == 0})
    if not check:
        check.append({'text': 'Are there blank runes, and is there room for new ones?'})
    if spell:
        check.append({'text': f'Spell hotkey: {spell.key}'})
    return {'title': f"The game refused the cast{'' if tries == 1 else f' {tries} times'}", 'tries': tries,
            'since': at(runner.casting.refused_at), 'nextTry': at(runner.casting.casts.resume_at or now), 'check': check}


def live_session(runner, routine, waiting=None):
    """The session of a BotRunner. `waiting`: why no keys are sent to the game now, if so."""
    record, now = runner.record, runner.clock()
    offset = record.wall() - now

    def at(moment):
        return round((moment + offset) * 1000)

    readings = runner.readings(now)
    change = runner.engine.last_change
    cast = runner.last_inputs.get('rune')
    context = runner.get_context()
    front = not waiting or bool(context and context.focused)
    away = record.track[-1]['phase'] == AWAY
    seen = runner.soul.seen
    reconnects = runner.switched_on('relog', runner.get_settings())
    return {
        'mode': 'ended' if record.ended else 'running', 'count': 0, 'now': at(now), 'startedAt': at(runner.started_at),
        'phase': runner.phase.id, 'enteredAt': at(runner.engine.entered_at),
        'reason': change.reason if change else 'since the start',
        'held': _held(runner, routine, at), 'front': front, 'wait': waiting if front else None,
        'away': {'until': None, 'text': runner.relogger.status if reconnects else 'Reconnect is off'}
        if away and runner.relogger else None,
        'trouble': _trouble(runner, at, now), 'readings': readings,
        'soulReadable': runner.soul.state != 'unknown', 'soulSeen': {'value': seen[0], 'at': at(seen[1])} if seen else None,
        'mana': runner.mana.value or 0, 'soul': runner.soul.value or 0,
        'blanks': readings.get('blanks') or 0, 'finished': readings.get('finished_runes') or 0, 'capacity': readings.get('capacity') or 0,
        'bootsOut': bool(readings.get('boots_out')), 'castAt': at(cast) if cast is not None else None,
        'confirming': runner.casting.confirming,
        'track': list(record.track), 'events': list(record.events), 'casts': record.casts, 'runes': record.runes,
        'manaSpent': record.mana_spent, 'ended': record.ended, 'heard': record.chat[-SHOWN:],
        'unanswered': runner.listening.unanswered(), 'answer': runner.answering.shown(),
    }

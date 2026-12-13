"""Cast the spell of the phase: whenever its mana is there, or every so often.

A cast is only believed once the mana dropped. When it did not, the game refused
it (no blank runes, no room): pause, and try again by itself, less and less often.
"""

import threading

from src.attempts import Attempts
from src.blocks.base import DoWhen, duration

REFUSED_PAUSES = (60, 120, 240, 300)     # after a cast the game refused, the last one again and again
CONFIRM_SECONDS = 5                      # of readable mana without a drop: the game refused the cast


class Casting(DoWhen):
    name = 'rune'
    after = ('boots', 'ring')            # they give up by themselves after a few tries

    def __init__(self, bot):
        super().__init__(bot)
        self.retry = threading.Event()   # whatever made the game refuse may be over
        self.casts = Attempts(limit=1, pauses=REFUSED_PAUSES)     # paused: the game refused a cast
        self.refused_at = None           # the first of those refusals
        self.awaiting = None             # (mana before, cost, when) of a cast that is not confirmed yet
        self.taken = 0                   # casts the game took since this phase began
        self.mana_watched = 0.0          # seconds mana was readable since the last cast
        self._last_look = None
        self.spell = None                # what was cast last
        self.ready_at = 0
        self.last_rune_at = bot.clock()  # start counts as a cast: no stall right after Start

    # --- what changed

    def switched_on_again(self, now):
        self.last_rune_at = now

    def back_in_game(self, now):
        self.last_rune_at = now          # not a stall

    def phase_changed(self, change, now):
        self.next_at = 0
        self.taken = 0
        spell = change.target.spell
        if spell is not None and spell.makes_rune and change.target.ring == 'with_runes':
            # Back to making runes (soul recovered): a fresh start like Start, so the ring
            # goes back on now instead of waiting for the first rune cast.
            self.last_rune_at = self.bot.clock()

    # --- what it sees

    @property
    def mana_driven(self):
        spell = self.bot.phase.spell
        return spell is not None and spell.mana is not None

    def numbers(self, values):
        return {'mana'} if self.bot.engine.flow.uses_mana and self.bot.enabled(self.name, values) else set()

    def look(self, values, now):
        if self.bot.wants('soul', values):
            self._check_soul(values, now)
        if self.bot.wants('mana', values):
            self._check_mana(values, now)
        else:
            self.awaiting = None
            self.casts.resume()

    def _check_soul(self, values, now):
        """A failed read is 'unknown', never zero: a spell that uses soul waits."""
        soul, previous = self.bot.soul, self.bot.soul.state
        if not self.bot.look_at('soul', values, now) or soul.waiting:
            return
        if soul.state != previous and 'soul' in self.bot.phase.cast_needs:
            self.next_at = 0
            if soul.state == 'unknown':
                self.bot.log(f'Soul count unreadable ({soul.details}); rune casting paused')
                self.bot.incident(f'Soul count unreadable ({soul.details})', 'soul_unreadable')
            elif previous == 'unknown':
                self.bot.log(f'Soul readable again: {soul.value}')

    def _check_mana(self, values, now):
        bot, mana = self.bot, self.bot.mana
        if mana.follow(values.get('mana_region')) or self.retry.is_set():
            mana.next_at = 0
            self.awaiting = None
            self.casts.reset()
            self.retry.clear()
        if self.casts.pause_over(now):
            # The usual causes (no blank runes, no capacity) get fixed in the
            # game: try again by itself instead of idling until a click.
            self.awaiting = None
            self.casts.resume()
            bot.log('Spells: trying again after the refused cast')
        if not bot.look_at('mana', values, now):
            return
        since_last = now - self._last_look if self._last_look is not None else 0
        self._last_look = now
        if self.awaiting is None:
            return
        before, cost, _ = self.awaiting
        if mana.value is not None and mana.value <= before - max(1, cost * 0.5):
            self.awaiting = None
            self.casts.clear()
            self._taken(self.spell, cost)
        elif mana.raw is not None and not mana.waiting:
            # Count only time in which mana could actually be read. Checks
            # run every 0.5 s while Tibia is focused; while focus is away or
            # the area is covered nothing is counted, so returning to the
            # game cannot look like "5 seconds without a mana drop". A new
            # number still waiting for its confirming capture decides nothing.
            self.mana_watched += min(since_last, 0.5)
            if self.mana_watched >= CONFIRM_SECONDS and not self.casts.paused:
                self._refused(now)

    def _taken(self, spell, mana):
        self.taken += 1
        self.bot.record.cast(spell, mana)

    def _refused(self, now):
        pause = self.casts.fail(now)
        if self.casts.rounds == 1:
            self.refused_at = now
        self.bot.chat_seen = True        # worth an Escape even if the chat was never seen
        self.bot.log(f'Spells paused: the game did not cast (mana did not drop). Check blank runes, '
                     f'capacity and the spell hotkey. Trying again in {pause // 60} min.')
        self.bot.incident(f'Spells paused: mana did not drop after a cast (refusal {self.casts.rounds})', 'spells_paused')

    def readings(self, values, now):
        known = {'minutes_since_rune': (now - self.last_rune_at) / 60, 'session_runes': self.bot.record.runes,
                 'phase_casts': self.taken}
        if self.bot.enabled(self.name, values):
            known['casts_refused'] = self.casts.paused
        return known

    @property
    def confirming(self):
        return self.awaiting is not None and not self.casts.paused

    def coming(self, values, now):
        """A cast is being confirmed: small talk waits."""
        return self.confirming

    # --- what it does

    def keys(self, values):
        return [self.bot.phase.spell.key] if self.bot.phase.spell else None

    def every(self, values):
        spell = self.bot.phase.spell
        return (spell.interval, spell.interval_max, self.bot.phase.id) if spell and spell.interval else None

    def conditions_hold(self, now):
        if not self.mana_driven:
            return None
        if self.name in self.bot.errors and now < self.next_at:
            return False
        return not self.casts.paused and self.awaiting is None and now >= self.ready_at and self._enough()

    def _enough(self):
        return all(c.check({'mana': self.bot.mana.value}) for c in self.bot.phase.spell.when)

    def possible(self, values):
        """The phase has a spell, and the numbers it depends on can be read."""
        return self.bot.phase.spell is not None and not (
            'soul' in self.bot.phase.cast_needs and self.bot.soul.value is None)

    def do(self, values):
        bot, spell = self.bot, self.bot.phase.spell
        bot.features.make_rune(spell.key)
        bot.sent(self.name)
        if spell.makes_rune:
            # Rings serve rune making: other spells do not keep the ring on.
            self.last_rune_at = bot.clock()
        bot.write_log(f"{'Runes' if spell.makes_rune else 'Alternate spell'}: pressed {spell.key}")
        self.spell = spell
        if self.mana_driven:
            sent_at = bot.clock()
            self.awaiting = (bot.mana.value, spell.mana, sent_at)
            self.mana_watched = 0.0
            # Prevents rapid duplicates; mana, rather than an estimated
            # regeneration interval, determines when a spell is ready.
            self.ready_at = sent_at + 2
        else:
            self._taken(spell, None)

    # --- what it tells

    def status(self, values, now):
        text, attention = self._status(now)
        return {'rune': text, 'rune_paused': attention, 'mana_fault': self.casts.paused}

    def _status(self, now):
        bot = self.bot
        phase, spell, soul, mana = bot.phase, bot.phase.spell, bot.soul, bot.mana
        if 'rune' in phase.paused:
            return bot.paused_text(), True
        if 'soul' in phase.cast_needs and soul.value is None and soul.state == 'unknown':
            return 'Soul count unreadable; rune casting paused', True
        start = ''
        if soul.value is not None:
            # "Soul 3/5" while the phase waits for a soul count, "Soul 120" otherwise.
            goals = [c.value for t in bot.engine.flow.exits(phase.id) for c in t.when
                     if c.sensor == 'soul' and c.op == '>=']
            start = f"Soul {soul.value}{f'/{min(goals)}' if goals else ''} · "
        if spell is None:
            return start + phase.idle_note, True
        if not self.mana_driven:
            due = duration(self.next_at - now)
            text = start + (f'next action in {due}' if spell.makes_rune else f'alternate spell in {due}')
            return text[0].upper() + text[1:], False
        if self.casts.paused:
            return start + ('Spells paused: the game did not cast (blank runes? capacity?); '
                            f'trying again in {duration(self.casts.resume_at - now)}'), True
        if mana.value is None:
            return start + 'Mana unreadable; spell casting paused', True
        if self.awaiting is not None:
            return start + f'Mana {mana.value} · waiting to confirm the cast spent mana', False
        state = 'ready' if self._enough() else 'waiting for mana'
        return start + f"Mana {mana.value}/{spell.mana} · {'rune' if spell.makes_rune else 'alternate spell'} · {state}", False

"""Keep a ring on while the phase wants one, and take it off when it would only burn its charges."""

import threading

from src.blocks.base import Keep, region_tuple
from src.game_mouse import slot_and_backpack


class Ring(Keep):
    name = 'ring'

    def __init__(self, bot, slot):
        super().__init__(bot)
        self.slot = slot                 # RingBot: looks at the slot and presses the hotkeys
        self.slot.reset()
        self.retry = threading.Event()   # whatever kept a ring from going on may be over
        self.stalled = False             # it should be off now

    def sync(self, values, now):
        if not self.bot.enabled(self.name, values) or self.retry.is_set():
            self.slot.reset()
            self.retry.clear()

    def forget_pictures(self):
        self.retry.set()

    def keys(self, values):
        return [values['ring_key']]

    def coming(self, values, now):
        """The slot was seen empty and the ring is being put on: runes wait for it."""
        return self.bot.enabled(self.name, values) and not self.stalled and self.slot.coming(now)

    def _stall_changed(self, values, now):
        """Should the ring be off now? Returns True when that changed.

        The phase decides: "off" at once, "on" always, or "with_runes": off
        while Runes is on but no rune was cast for ring_stall_minutes. Whatever
        stops the casting (paused spells, low soul, unreadable numbers, focus
        away), a ring left on burns its charges for nothing. The next rune
        cast brings ring replenishment back.
        """
        bot, policy = self.bot, self.bot.phase.ring
        minutes = values.get('ring_stall_minutes') or 4
        stalled = policy == 'off' or (policy == 'with_runes' and bool(values.get('rune_enabled'))
                                      and bot.readings(now)['minutes_since_rune'] >= minutes)
        if stalled == self.stalled:
            return False
        self.stalled = stalled
        self.slot.empty_frames = self.slot.nonempty_frames = 0
        self.slot.removals.reset()
        if not stalled:
            bot.log('Ring replenishment resumed')
            return True
        action = ('taking the ring off' if policy == 'off' or (values.get('ring_unequip_key') or '').strip()
                  else 'no unequip hotkey set, so the ring stays on')
        if policy == 'off':
            bot.log(f'{bot.phase.label}: no ring in this phase; {action}')
        elif now - bot.last_inputs.get('rune', float('-inf')) < minutes * 60:
            # Only a spell that makes no rune (soul low): expected, not an incident.
            bot.log(f'Only the alternate spell for {minutes} min: pausing ring replenishment; {action}')
        else:
            bot.log(f'No rune cast for {minutes} min: pausing ring replenishment; {action}')
            bot.incident(f'No rune cast for {minutes} min', 'rune_stall')
        return True

    def act(self, values, now):
        if not self.bot.enabled(self.name, values):
            return False
        if self._stall_changed(values, now):
            return True
        return self._take_off(values, now) if self.stalled else self._put_on(values, now)

    def _may_go_on(self):
        """Asked again between looking at the slot and pressing the key."""
        bot = self.bot
        return not bot.stop.is_set() and bot.get_settings()['ring_enabled'] and bot.game_wait_reason() is None

    def _take_off(self, values, now):
        bot, key = self.bot, (values.get('ring_unequip_key') or '').strip()
        drag_off = None
        if not key:
            if bot.phase.ring != 'off':
                self.slot.status = 'Runes stalled: not re-equipping (set an unequip hotkey to take the ring off)'
                return False
            if bot.draft_wait_reason(None, values) is not None:
                return False
            drag_off = lambda: bot.features.drag_item(*slot_and_backpack('ring', region_tuple(values['ring_region'])))
        try:
            if self.slot.remove_cycle(key, region_tuple(values.get('ring_region')), self._may_go_on, now=now, drag_off=drag_off):
                bot.sent(self.name)
                bot.log(f"Rings: {f'pressed {key}' if key else 'dragged'} to take the ring off "
                        f"(attempt {self.slot.removals})")
                return True
            bot.errors.pop(self.name, None)
        except Exception as exc:
            bot.report_error(self.name, exc, now)
        return False

    def _put_on(self, values, now):
        bot, was_paused = self.bot, self.slot.paused
        try:
            sent = self.slot.run_cycle(values['ring_key'], region_tuple(values.get('ring_region')), self._may_go_on, now=now)
            bot.errors.pop(self.name, None)
            if self.slot.paused and not was_paused:
                bot.log(self.slot.status)
                bot.incident(f'Rings paused: {self.slot.status}', 'rings_paused')
            elif was_paused and not self.slot.paused:
                bot.log('Rings: trying again after the pause')
            if sent:
                bot.sent(self.name)
                bot.log(f"Rings: equip attempt {self.slot.equips}, pressed {values['ring_key']}")
                return True
        except Exception as exc:
            bot.report_error(self.name, exc, now)
        return False

    def status(self, values, now):
        text = self.slot.status
        if self.bot.phase.ring == 'off':
            text = f'{self.bot.phase.label}: no ring · {text}'
        return {'ring': text, 'ring_paused': self.slot.paused}

    def waiting_matters(self, values):
        return super().waiting_matters(values) and not self.slot.paused

"""Keep a ring on while the phase wants one, and take it off when it would only burn its charges."""

from src.blocks.base import region_tuple
from src.blocks.slot import Slot
from src.game_mouse import slot_and_backpack


class Ring(Slot):
    name = 'ring'

    def hotkey(self, values):
        return values['ring_key']

    def off_hotkey(self, values):
        return (values.get('ring_unequip_key') or '').strip()

    def region(self, values):
        return region_tuple(values.get('ring_region'))

    def readings(self, values, now):
        return {'ring_failed': self.slot.failing} if self.bot.enabled(self.name, values) else {}

    def should_be_off(self, values, now):
        """The phase decides: "off" at once, "on" always, or "with_runes": off
        while Runes is on but no rune was cast for ring_stall_minutes. Whatever
        stops the casting (paused spells, low soul, unreadable numbers, focus
        away), a ring left on burns its charges for nothing. The next rune
        cast brings ring replenishment back.
        """
        policy = self.bot.phase.ring
        return policy == 'off' or (policy == 'with_runes' and bool(values.get('rune_enabled'))
                                   and self.bot.readings(now)['minutes_since_rune'] >= self._patience(values))

    @staticmethod
    def _patience(values):
        return values.get('ring_stall_minutes') or 4

    def off_changed(self, values, now):
        bot, policy, minutes = self.bot, self.bot.phase.ring, self._patience(values)
        if not self.stalled:
            bot.log('Ring replenishment resumed')
            return
        action = ('taking the ring off' if policy == 'off' or self.off_hotkey(values)
                  else 'no unequip hotkey set, so the ring stays on')
        if policy == 'off':
            bot.log(f'{bot.phase.label}: no ring in this phase; {action}')
        elif now - bot.last_inputs.get('rune', float('-inf')) < minutes * 60:
            # Only a spell that makes no rune (soul low): expected, not an incident.
            bot.log(f'Only the alternate spell for {minutes} min: pausing ring replenishment; {action}')
        else:
            bot.log(f'No rune cast for {minutes} min: pausing ring replenishment; {action}')
            bot.incident(f'No rune cast for {minutes} min', 'rune_stall')

    def mouse_way_off(self, values):
        if self.bot.phase.ring != 'off':
            self.slot.status = 'Runes stalled: not re-equipping (set an unequip hotkey to take the ring off)'
            return None
        return slot_and_backpack('ring', self.region(values))

    def status(self, values, now):
        text = self.slot.status
        if self.bot.phase.ring == 'off':
            text = f'{self.bot.phase.label}: no ring · {text}'
        return {'ring': text, 'ring_paused': self.slot.paused}

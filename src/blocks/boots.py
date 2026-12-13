"""Keep charged soft boots on, and take them off in a phase that saves their charges."""

from src.attempts import Attempts
from src.blocks.base import Keep, region_tuple
from src.boots_swap import MAX_ATTEMPTS, RECHECK_SECONDS
from src.game_mouse import slot_and_backpack


class Boots(Keep):
    name = 'boots'
    uses_hotkeys = False
    always_looks = True

    def __init__(self, bot, slot, spare):
        super().__init__(bot)
        self.slot = slot                 # BootsWatch: what is worn now
        self.spare = spare               # BootsSwap: a charged pair in the backpack
        self.removals = Attempts(MAX_ATTEMPTS)

    def sync(self, values, now):
        if not self.bot.switched_on(self.name, values):
            self.slot.reset()
            self.spare.reset()

    def phase_changed(self, change, now):
        if change.source.boots != change.target.boots:
            self.removals.reset()
            self.slot.next_check = 0     # act on the boots now, not at the next 10 s check

    def forget_pictures(self):
        self.slot.template = None

    def pair_needed(self, values):
        """Why a charged pair has to go on now, or None. Not while the phase keeps the boots off."""
        if self.bot.phase.boots == 'off' or not self.bot.switched_on(self.name, values):
            return None
        if self.slot.empty:
            return 'No boots on'
        return 'Boots worn out' if self.slot.worn and values.get('boots_swap_enabled') else None

    def coming(self, values, now):
        """Nothing is worn yet; gives up on that after about a minute."""
        return self.pair_needed(values) == 'No boots on' and not self.spare.out

    def look(self, values, now):
        """What is in the slot, and is there a pair to put on?"""
        region = region_tuple(values.get('boots_region'))
        if not region or not self.bot.switched_on(self.name, values):
            return
        try:
            self.slot.check(region, now)
            needed = self.pair_needed(values)
            if needed and not self.spare.out:
                self.spare.look(now)
                if self.spare.out:
                    self.bot.log(f'{needed}: {self.spare.reason}')
            elif self.slot.fine:
                if self.spare.tries.count and not self.spare.out:
                    self.bot.log('Boots: the new pair is on')
                self.spare.reset()
            self.bot.errors.pop(self.name, None)
        except Exception as exc:
            self.bot.report_error(self.name, exc, now)

    def readings(self, values, now):
        if self.slot.worn is None:
            return {}
        found = {'boots_worn': self.slot.worn}
        if self.pair_needed(values):
            if self.spare.out:           # else still looking for a pair
                found['boots_out'] = True
        elif self.slot.worn and not values.get('boots_swap_enabled'):
            found['boots_out'] = True    # no spare is looked for
        elif self.slot.fine or self.bot.phase.boots == 'off':
            found['boots_out'] = False
        return found

    def act(self, values, now):
        """Put a pair on, or take the boots off in a phase without them."""
        bot, region = self.bot, region_tuple(values.get('boots_region'))
        if not region or not bot.switched_on(self.name, values):
            return False
        needed = self.pair_needed(values)
        resting = bot.phase.boots == 'off' and self.slot.fine and not self.removals.used_up(now)
        if not resting and not (needed and self.spare.ready):
            return False
        slot, backpack = slot_and_backpack('boots', region)
        try:
            if resting:
                self.removals.sent(now)
                bot.log(f'{bot.phase.label}: taking the soft boots off (try {self.removals})')
                bot.features.drag_item(slot, backpack)
            elif not self.spare.swap(slot, bot.features.drag_item, now):
                return False
            else:
                bot.log(f'{needed}: putting on a pair from the backpack (try {self.spare.tries})')
        except Exception as exc:
            bot.report_error(self.name, exc, now)
        self.slot.recheck(bot.clock() + RECHECK_SECONDS)
        bot.sent(self.name)
        return True

    def status(self, values, now):
        phase, needed, text = self.bot.phase, self.pair_needed(values), self.slot.status
        if needed and self.spare.status and not self.spare.out:
            text = f'{needed} · {self.spare.status}'
        elif phase.boots == 'off' and self.slot.empty:
            text = f'Soft boots off: {phase.label}'
        elif phase.boots == 'off' and self.removals.used_up(now) and self.slot.fine:
            text = 'Could not take the soft boots off (is the backpack full?)'
        elif self.slot.worn:
            # The phase's own way out ("soul 143/200"), not the ones every phase has (session time).
            ahead = next((t for t in self.bot.engine.flow.exits(phase.id) if t.source == phase.id), None)
            text = f"Boots worn out{f', {self.spare.reason}' if self.spare.out else ''} · {phase.label}" + (
                f" until {' and '.join(c.describe(self.bot.readings(now)) for c in ahead.when)}" if ahead else '')
        return {'boots': text}

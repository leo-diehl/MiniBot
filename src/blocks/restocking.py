"""Count the runes and blanks in the open bags, and move them in a phase that restocks."""

from src.blocks.base import Job, region_tuple
from src.readings import ConfirmedReading
from src.restock import LOOK_SECONDS, Done, Failed
from src.sensors import needing


class Restocking(Job):
    name = 'restock'
    uses_hotkeys = False

    def __init__(self, bot, work, confirmations):
        super().__init__(bot)
        self.work = work                 # Restock: one move at a time
        self.supplies = None             # the last View of the containers, None before the first look
        self.blanks = ConfirmedReading(confirmations)
        self.next_look = 0

    @property
    def result(self):
        return self.work.result

    @property
    def working(self):
        return self.bot.phase.task == 'restock'

    def forget(self):
        self.supplies, self.next_look = None, 0
        self.blanks.update(None)

    def phase_changed(self, change, now):
        self.forget()
        if change.target.task == 'restock':
            self.work.reset()
        elif change.source.task == 'restock':
            self.bot.retry_spells.set()  # a cast refused for want of blanks is over
            if isinstance(self.result, Failed):
                self.bot.log(f'Restock: {self.result.reason}')
            elif self.result:
                self.bot.log(f'Restock: {self.work.status.lower()}')

    def look(self, values, now):
        """Look at the containers while the phase waits for something in them."""
        bot = self.bot
        if (self.working or not bot.switched_on(self.name, values)
                or not needing(self.name) & bot.engine.flow.sensors(bot.phase.id)):
            self.forget()
            return
        if now < self.next_look:
            return
        self.next_look = now + LOOK_SECONDS
        try:
            view = self.work.look(region_tuple(values.get('capacity_region')))
            _, waiting = self.blanks.update(view.blanks)
            if waiting and self.supplies is None:
                self.next_look = now + 1
                return                   # the first count needs a second look that agrees
            self.supplies = view
            bot.errors.pop(self.name, None)
        except Exception as exc:
            self.forget()
            self.next_look = now + LOOK_SECONDS
            bot.report_error(self.name, exc, now)

    def readings(self, values, now):
        if self.working:
            return {'restocked': isinstance(self.result, Done), 'restock_failed': isinstance(self.result, Failed)}
        if self.supplies is None:
            return {}
        return {'capacity': self.supplies.capacity, 'finished_runes': self.supplies.finished, 'blanks': self.blanks.value}

    def act(self, values, now):
        """One step of a restocking phase."""
        bot = self.bot
        if not self.working:
            return False
        if not bot.switched_on(self.name, values):
            self.work.result = self.result or Failed('Rune restocking is switched off or not set up')
            return False
        try:
            moved = self.work.step(region_tuple(values.get('capacity_region')), bot.features.drag_item, now, bot.log)
            bot.errors.pop(self.name, None)
        except Exception as exc:
            self.work.error(exc, now)
            bot.report_error(self.name, exc, now)
            return False
        if moved:
            bot.sent(self.name)
        return moved

    def status(self, values, now):
        text, attention = self._status()
        return {'restock': text, 'restock_paused': attention}

    def _status(self):
        failed = isinstance(self.result, Failed)
        if self.working:
            return self.work.status, failed
        start = f'{self.work.status} · ' if failed else ''
        if self.supplies is None:
            return start + f'Not needed in this phase ({self.bot.phase.label})', failed
        shown = [f'{name} {value if value is not None else "?"}' for name, value in
                 (('Blanks', self.supplies.blanks), ('finished', self.supplies.finished), ('capacity', self.supplies.capacity))]
        if self.supplies.work is None:
            return start + 'The work bag is not in sight: open it, or restocking cannot start', True
        return start + ' · '.join(shown), failed or self.supplies.blanks is None

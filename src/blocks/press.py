"""Press a hotkey: whenever something is true (a potion at low mana), every so often, or both."""

from src.blocks.base import DoWhen, duration
from src.sensors import Condition

USUAL_PAUSE = 2         # seconds between two presses, when nothing else is said


def conditions(item):
    return tuple(Condition(c['sensor'], c['op'], c.get('value')) for c in item['when'])


class Press(DoWhen):
    """One that the user made; `item` is its entry in routine['own']."""

    def __init__(self, bot, item):
        super().__init__(bot)
        self.name, self.item = f"own:{item['id']}", item
        self.sent_at = float('-inf')

    @property
    def when(self):
        return conditions(self.item)

    def every(self, values):
        return self.item.get('every') or USUAL_PAUSE, None, None

    def numbers(self, values):
        return {c.sensor for c in self.when} if self.bot.enabled(self.name, values) else set()

    def conditions_hold(self, now):
        if not self.when:
            return None
        if now < self.next_at or not all(self._fresh(c.sensor) for c in self.when):
            return False
        readings = self.bot.readings(now)
        return all(c.check(readings) for c in self.when)

    def _fresh(self, sensor):
        """A number from before the last press would have it drink twice."""
        number = self.bot.number(sensor)
        return number is None or not number.waiting and (number.seen is None or number.seen[1] > self.sent_at)

    def keys(self, values):
        return [self.item['hotkey']]

    def do(self, values):
        bot = self.bot
        bot.features.make_rune(self.item['hotkey'])
        bot.sent(self.name)
        self.sent_at = bot.clock()
        self.next_at = self.sent_at + self.every(values)[0]
        bot.write_log(f"{self.item['name']}: pressed {self.item['hotkey']}")

    def status(self, values, now):
        if self.bot.phase.keeps(self.item['id']) is None:
            return {self.name: f'Not in this phase ({self.bot.phase.label})'}
        if not self.when:
            return {self.name: f'Next in {duration(self.next_at - now)}'}
        wanted = ' and '.join(c.describe() for c in self.when)
        return {self.name: f"When {wanted}" + (f' · again in {duration(self.next_at - now)}' if now < self.next_at else '')}

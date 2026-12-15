"""Tell you on your phone: when something becomes true, or when a phase begins."""

from src import notify
from src.blocks.base import Block, duration
from src.blocks.press import conditions

USUAL_PAUSE = 60        # seconds between two, when nothing else is said


class Notify(Block):
    """One that the user made; `item` is its entry in routine['own'].

    It presses nothing, so it waits for nobody: not for Tibia in front, nor for a block that is busy.
    """

    uses_hotkeys = False
    always_looks = looks_while_out = True

    def __init__(self, bot, item):
        super().__init__(bot)
        self.name, self.item = f"own:{item['id']}", item
        self.notice = self._told = None
        self.sent_at = float('-inf')
        self._new = True                # it was not true before: once is enough for each time

    @property
    def when(self):
        return conditions(self.item)

    def numbers(self, values):
        return {c.sensor for c in self.when} if self.bot.enabled(self.name, values) else set()

    def look(self, values, now):
        self._follow()
        if not self.when:
            return
        readings = self.bot.readings(now)
        each = [c.check(readings) for c in self.when]
        if False in each:
            self._new = True
            if self.notice:
                self.notice.over()
        elif None not in each and self._new and self.bot.enabled(self.name, values) \
                and now - self.sent_at >= (self.item.get('every') or USUAL_PAUSE):
            self._send(now)

    def phase_changed(self, change, now):
        here, values = change.target.keeps(self.item['id']) is not None, self.bot.get_settings()
        if self.notice and not self.when and not here and not change.target.ends_session:
            self.notice.over()
        # Nothing is read any more once the session ends, so there the phase itself is the reason.
        if here and (not self.when or change.target.ends_session) and self.bot.switched_on(self.name, values):
            self._send(now)

    def stopped(self):
        if self.notice:
            self.notice.over()

    def _send(self, now):
        if self.notice:
            self.notice.over()
        self.sent_at, self._new, self._told = now, False, None
        self.notice = self.bot.notify(self.item.get('text') or self.item['name'], bool(self.item.get('urgent')))
        self.bot.log(f"{self.item['name']}: notifying you")

    def _follow(self):
        """Say what became of it, once."""
        notice = self.notice
        if notice is None or notice.state == self._told:
            return
        self._told = notice.state
        if notice.state == 'seen':
            self.bot.log(f"{self.item['name']}: you confirmed it")
        elif notice.state == 'failed':
            self.bot.log(f"{self.item['name']}: not sent. {notice.why}")
            self.bot.incident(f"{self.item['name']}: the notification was not sent", 'notify_failed')

    def status(self, values, now):
        if self.notice:
            ago = f'{duration(now - self.sent_at)} ago'
            if self.notice.state == 'failed':
                return {self.name: f'Not sent {ago}. {self.notice.why}', f'{self.name}_paused': True}
            return {self.name: {'sending': 'Sending…', 'sent': f'Sent {ago}', 'seen': f'Sent {ago}, and you confirmed it'}[self.notice.state]}
        if self.bot.phase.keeps(self.item['id']) is None:
            return {self.name: f'Not in this phase ({self.bot.phase.label})'}
        return {self.name: 'When ' + (' and '.join(c.describe() for c in self.when) or 'the phase begins')}

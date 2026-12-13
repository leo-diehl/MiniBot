"""Turn around and say something now and then (src/session_activity.py)."""

from src.blocks.base import Block


class Idle(Block):
    name = 'idle'                        # two switches, "dance" and "chat"
    after = ('rune',)
    uses_hotkeys = False

    def __init__(self, bot, activity):
        super().__init__(bot)
        self.activity = activity

    @property
    def busy(self):
        return self.activity.input_pending

    def sync(self, values, now):
        on = {feature for feature in ('dance', 'chat') if self.bot.enabled(feature, values)}
        self.activity.sync(values, on, now)

    def held_up(self, values, now):
        return None                      # asks for more than the others by itself: you are idle, the chat is empty

    def act(self, values, now):
        """Begin a turn or a message. The least important block, so the last one."""
        if self.waits_for_another(values, now):
            return False
        return bool(self.activity.step(self.bot.get_context(), self.bot.clock()))

    def go_on(self, now):
        self.activity.step(self.bot.get_context(), now)

    def status(self, values, now):
        return self.activity.status(now)

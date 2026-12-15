"""What every block has in common.

A block is one thing the bot does. There are three kinds:
    Keep      holds something in a state (a ring on, boots on)
    DoWhen    acts each time something is true (cast at 985 mana, eat every 3 min)
    Job       works until it is done or failed (restocking)

BotRunner goes through its blocks in order, every tick:
    sync()    settings or the phase may have changed
    look()    read the screen; never sends input
    act()     use the keyboard or mouse if it is time. The first block that did
              ends the tick, so the order of the blocks is who goes first.
A block that others have to wait for says so with coming(); they name it in `after`.

BotRunner answers for what all of them need: is the game listening, is the block
switched on, which phase is it, and where to report. What a block has to know
about the others it gets from the readings, from when they last sent something,
and through `after`, so one can be added or taken out without touching the rest.
"""

import math


def duration(seconds):
    seconds = max(0, math.ceil(seconds))
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f'{hours}h {minutes:02d}m'
    return f'{minutes}m {seconds:02d}s' if minutes else f'{seconds}s'


def region_tuple(region):
    return tuple(region[key] for key in ('left', 'top', 'width', 'height')) if region else None


class Block:
    name = None             # as in the settings: "<name>_enabled"
    after = ()              # blocks that go first while they are coming()
    uses_hotkeys = True     # shows in its status that the game is not listening
    always_looks = False    # also looks while another block is in the middle of something
    looks_while_out = False  # also looks while the character is out of the game: it presses nothing
    busy = False            # in the middle of something: nobody else may act

    def __init__(self, bot):
        self.bot = bot

    # --- what changed

    def sync(self, values, now):
        """After an edit or a change of phase: start, stop or reschedule."""

    def phase_changed(self, change, now):
        """The flow went on to change.target."""

    def back_in_game(self, now):
        """Logged in again. The time away was nobody's fault."""

    def stopped(self):
        """The user pressed Stop."""

    def forget_pictures(self):
        """A picture this block compares with was replaced."""

    # --- what it sees

    def numbers(self, values):
        """The numbers it needs read, whatever the rules of the phase use."""
        return set()

    def look(self, values, now):
        """Read the screen. Never sends input."""

    def readings(self, values, now):
        """{sensor: value} for the rules. A sensor nobody looked at is left out, never guessed."""
        return {}

    def coming(self, values, now):
        """It is about to act: blocks with this one in `after` wait."""
        return False

    # --- what it does

    def keys(self, values):
        """The hotkeys it would send; [] for the mouse or other keys, None for nothing at all now."""
        return []

    def held_up(self, values, now):
        """Why it may not act now, or None."""
        return self.bot.game_wait_reason(now) or self.bot.draft_wait_reason(self, values)

    def waits_for_another(self, values, now):
        return any(self.bot.block(name).coming(values, now) for name in self.after)

    def act(self, values, now):
        """Use the keyboard or mouse if it is time. Returns whether it did."""
        return False

    def go_on(self, now):
        """The next part of what it is busy with."""

    # --- what it tells

    def status(self, values, now):
        """{name: text} for the Activities page, and {name_paused: True} when it needs attention."""
        return {}

    def waiting_matters(self, values):
        """Would it act if the game were listening?"""
        return self.bot.enabled(self.name, values)


class Keep(Block):
    """Holds something in a state, and says with coming() while it is not there yet."""


class Job(Block):
    """Works until `result` is there."""
    result = None


class DoWhen(Block):
    """Acts each time it is due: after an interval, or whenever its conditions are true."""

    def __init__(self, bot):
        super().__init__(bot)
        self.next_at = 0
        self._every = None
        self._was_on = False

    def every(self, values):
        """(seconds, maximum or None, what it belongs to), or None when no interval drives it."""
        raise NotImplementedError

    def conditions_hold(self, now):
        """Instead of the interval: is it due? None when the interval decides."""
        return None

    def possible(self, values):
        """Could it do anything at all now?"""
        return True

    def do(self, values):
        """Act. Returns False when it did not, after all."""
        raise NotImplementedError

    def switched_on_again(self, now):
        pass

    def sync(self, values, now):
        every = self.every(values)
        before, on = self._every, self.bot.enabled(self.name, values)
        # An edit restarts the countdown; a new phase brings its own interval and acts at once.
        if before and every and every != before and every[2] == before[2]:
            self.next_at = now + self._random(every)
        self._every = every
        if on and not self._was_on:
            self.next_at = 0
            self.switched_on_again(now)
        self._was_on = on

    def _random(self, every):
        return self.bot.features.random_interval(every[0], every[1] or every[0])

    def act(self, values, now):
        if not self.bot.enabled(self.name, values):
            return False
        held = self.conditions_hold(now)
        if not (now >= self.next_at if held is None else held) or not self.possible(values):
            return False
        if self.waits_for_another(values, now):
            return False
        try:
            # The game may have stopped listening since the tick began.
            if self.bot.game_wait_reason() is None and self.do(values) is not False:
                every = self.every(values)
                if every and held is None:
                    self.next_at = self.bot.clock() + self._random(every)
            self.bot.errors.pop(self.name, None)
        except Exception as exc:
            self.next_at = now + 5
            self.bot.report_error(self.name, exc, now)
        return True

"""Numbers read off the screen: how often to look, and when to believe what was seen."""


class ConfirmedReading:
    """Ignore one-frame glitches: a jump needs a second capture that agrees.

    "Agree" means within `tolerance`, because some numbers move on their own
    between captures: mana regenerates, so two exact matches in a row may
    never happen (that stalled spell confirmation). Small changes from the
    trusted value are accepted at once; a jump (a cast, or a misread frame)
    is trusted once the next capture lands near it. An unreadable capture
    clears the value at once: not knowing must pause actions immediately.
    """

    def __init__(self, required=2, tolerance=0):
        self.required = required
        self.tolerance = tolerance
        self.value = None
        self.candidate = None
        self.count = 0

    def _near(self, a, b):
        return a is not None and b is not None and abs(a - b) <= self.tolerance

    def update(self, reading):
        """Returns (trusted value, waiting); waiting means "keep the previous state"."""
        if reading is None:
            self.value, self.candidate, self.count = None, None, 0
            return None, False
        if self._near(reading, self.value):
            self.value, self.candidate, self.count = reading, None, 0
            return self.value, False
        self.count = self.count + 1 if self._near(reading, self.candidate) else 1
        self.candidate = reading
        if self.count >= self.required:
            self.value, self.candidate, self.count = reading, None, 0
            return self.value, False
        return self.value, True


class ScreenNumber:
    """One number on the screen, and what is known about it.

    The caller looks: due(), then saw() or failed(). `state` keeps three things apart that must never be
    mixed up: 'unchecked' (nobody looked), 'unknown' (looked, could not read it) and 'read'.
    """

    def __init__(self, every, confirmations=2, tolerance=0):
        self.every = every              # seconds between looks
        self.confirm = ConfirmedReading(confirmations, tolerance)
        self.region = None
        self.details = ''               # how the last look went, for the log
        self.seen = None                # (value, when) of the last one that could be read
        self.raw = None                 # the last look alone, before it was confirmed
        self.waiting = False            # ...and it still needs a second one that agrees
        self.forget()

    def forget(self):
        """Nobody needs it now, or it may be out of date: look again before using it."""
        self.value, self.checked, self.next_at = None, False, 0

    @property
    def state(self):
        if not self.checked:
            return 'unchecked'
        return 'unknown' if self.value is None else 'read'

    def follow(self, region):
        """Where it is on the screen. Looks at once and returns True when that changed."""
        if region == self.region:
            return False
        self.region, self.next_at = region, 0
        return True

    def due(self, now):
        if now < self.next_at:
            return False
        self.next_at = now + self.every
        return True

    def saw(self, raw, details, now):
        """`raw` is None when it could not be read. An unconfirmed number changes nothing yet."""
        self.raw, self.details = raw, details
        value, self.waiting = self.confirm.update(raw)
        if self.waiting:
            return
        self.value, self.checked = value, True
        if value is not None:
            self.seen = value, now

    def failed(self):
        """The look itself went wrong."""
        self.raw, self.waiting, self.value, self.checked = None, False, None, True

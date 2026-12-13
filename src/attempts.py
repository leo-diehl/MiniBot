"""Trying something in the game until it is seen to work.

Nothing in the game says whether a key or a drag did anything: that shows a
moment later, on the screen. So every action goes the same way: send it, wait
until its result can be seen, try again, and after `limit` tries stop. What
happens then is the only real difference: pause and start over, or give up.

This only counts and keeps time. The caller sends the input and looks at the
screen; it says sent(), then clear() once it worked, or fail() once it did not.
"""


class Attempts:
    def __init__(self, limit=3, settle=0, pauses=()):
        """`settle`: seconds before a try shows its result. `pauses`: how long to wait after each round
        of `limit` tries that failed; the last one repeats."""
        self.limit, self.settle, self.pauses = limit, settle, pauses
        self.reset()

    def reset(self):
        """As if nothing was ever tried."""
        self.next_at = 0            # not again before this
        self.resume_at = None       # while paused: when it goes on by itself
        self.clear()

    def clear(self):
        """It worked, or is no longer wanted: the next time gets all its tries. A wait or pause stays."""
        self.count = 0              # tries in this round
        self.rounds = 0             # failed rounds in a row

    def sent(self, now):
        self.count += 1
        self.next_at = now + self.settle

    def settling(self, now):
        """The last try may still show its result."""
        return now < self.next_at

    def used_up(self, now):
        """All tries are done, and the last one had its time."""
        return self.count >= self.limit and not self.settling(now)

    # --- pausing

    @property
    def paused(self):
        return self.resume_at is not None

    def fail(self, now):
        """This round did not work: pause. Returns for how many seconds."""
        self.rounds += 1
        pause = self.pauses[min(self.rounds, len(self.pauses)) - 1]
        self.resume_at = now + pause
        return pause

    def resume(self):
        """End the pause; the rounds that failed still count for the length of the next one."""
        self.count, self.next_at, self.resume_at = 0, 0, None

    def pause_over(self, now):
        return self.paused and now >= self.resume_at

    def __str__(self):
        return f'{self.count}/{self.limit}'

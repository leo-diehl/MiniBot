"""Write your answer into the game's chat, as you sent it from the page.

It works in any phase, and everything else waits until it is done. Nothing is sent
unless the box in the game holds exactly your text: it is read back before Enter.
"""

import itertools

from src.blocks.base import Block

MOST = 200                  # letters
WAIT_SECONDS = 20           # for Tibia to listen
STUCK_SECONDS = 4           # the box does not become what it should be
AT_ONCE = 4                 # letters or backspaces in one tick
PLAIN = str.maketrans({'\u2018': "'", '\u2019': "'", '\u201c': '"', '\u201d': '"', '\u2013': '-', '\u2014': '-',
                       '\u2026': '...', '\u00a0': ' '})       # what a phone makes of them
SAY, TELL = '#s ', '@{}@ '    # nearby and to one person, whatever tab is open
NUMBERS = itertools.count(1)


class Unsendable(ValueError):
    """Its text is for the user."""


def cleaned(text):
    """The text as the game takes it."""
    text = ' '.join(text.translate(PLAIN).split())
    if not text:
        raise Unsendable('Write something first')
    if len(text) > MOST:
        raise Unsendable(f'Too long: {len(text)} letters, and {MOST} fit')
    strange = sorted({letter for letter in text if ord(letter) > 255 or not letter.isprintable()})
    if strange:
        raise Unsendable(f"The game has no {' '.join(strange)}")
    return text


class Answering(Block):
    name = 'answer'
    uses_hotkeys = False
    always_looks = True

    def __init__(self, bot):
        super().__init__(bot)
        self.job = None             # the last answer, done or not: {'id', 'text', 'to', 'state', 'why', 'draft'}
        self._step = None           # 'erase', 'type', 'check', 'sent', 'clean' while it is written
        self._typed, self._since, self._key_at, self._asked_at = '', 0, 0, 0

    # --- from the page

    def begin(self, text, to=None, erase=False):
        """`to`: the name of somebody who wrote, or None for everybody nearby. `erase`: also text that is yours."""
        if self.job and self.job['state'] == 'sending':
            raise Unsendable('Your last answer is still being written')
        text = cleaned(text)
        if to is not None and to not in {message['name'] for message in self.bot.record.chat if not message['mine']}:
            raise Unsendable(f'{to} did not write to you')
        self._asked_at, self._fronted = self.bot.clock(), False
        self.job = {'id': next(NUMBERS), 'text': text, 'to': to, 'erase': erase, 'state': 'sending', 'why': None, 'draft': None}

    def shown(self):
        return {name: self.job[name] for name in ('id', 'state', 'why', 'draft')} if self.job else None

    # --- doing it

    @property
    def payload(self):
        return (TELL.format(self.job['to']) if self.job['to'] else SAY) + self.job['text']

    @property
    def waits(self):
        return self.job is not None and self.job['state'] == 'sending' and self._step is None

    @property
    def busy(self):
        return self._step is not None

    def _not_ready(self, now):
        context = self.bot.get_context()
        if context is None or not 0 <= now - context.observed_at <= 1:
            return 'MiniBot cannot see the game'
        if not context.focused:
            return 'Tibia is not in front'
        if not context.turn_ready or not context.chat_ready:
            return "Tibia's chat takes no text. Is Chat on, and no other window open in the game?"
        return None

    def look(self, values, now):
        if not self.waits:
            return
        self.bot.idle.activity.cancel('You answer')         # its small talk can wait
        if now >= self._asked_at + WAIT_SECONDS:
            self._done('failed', self._not_ready(now) or 'Tibia did not listen')

    def held_up(self, values, now):
        return None                 # asks for other things than the others

    def act(self, values, now):
        if not self.waits:
            return False
        if self._not_ready(now):
            context = self.bot.get_context()
            if not self._fronted and context and not context.focused:
                self._fronted = True
                try:
                    self.bot.features.to_front()
                except Exception as exc:
                    self.bot.report_error(self.name, exc, now)
            return False
        if self.bot.get_context().observed_at <= self._asked_at:
            return False                # you may have typed something since
        draft = self.bot.get_context().chat_draft
        if draft and not self.job['erase'] and not self._mine(draft, values):
            self.job['draft'] = draft
            self._done('failed', "There is text in Tibia's chat that was not sent")
            return False
        self._go('erase' if draft else 'type', now)
        return True

    def _mine(self, draft, values):
        """Did MiniBot leave this in the box?"""
        small_talk = (SAY + message for message in values.get('chat_messages') or ())
        return any(text.startswith(draft) for text in small_talk) or draft.startswith('@') and draft.rstrip().endswith('@')

    def _go(self, step, now):
        self._step, self._since, self._typed = step, now, self._typed if step in ('check', 'sent') else ''

    def go_on(self, now):
        if self._not_ready(now):
            if now - self._since >= STUCK_SECONDS:
                self._fail(now, self._not_ready(now), clean=False)
            return
        context = self.bot.get_context()
        if context.observed_at <= self._key_at:
            return                  # the box as it was before the last key
        try:
            getattr(self, f'_{self._step}')(context.chat_draft, now)
        except Exception as exc:        # no key went out: the bot goes on without this answer
            self.bot.report_error(self.name, exc, now)
            self._done('failed', f'The Mac did not take the keys: {exc}')

    def _keys(self, send):
        send(self.bot.features.controls)
        self._key_at = self.bot.clock()
        self.bot.sent(self.name)

    def _fail(self, now, why, clean=True):
        self.job['why'] = why
        if clean:
            self._go('clean', now)
        else:
            self._done('failed', why)

    def _backspace(self, draft):
        def send(controls):
            for _ in range(min(AT_ONCE, len(draft))):
                controls.press('backspace')
        self._keys(send)

    def _stuck(self, now):
        return now - self._since >= STUCK_SECONDS

    def _erase(self, draft, now):
        if not draft:
            self._go('type', now)
        elif draft != self._typed:          # it gets shorter
            self._typed, self._since = draft, now
            self._backspace(draft)
        elif self._stuck(now):
            self._fail(now, "The text in Tibia's chat could not be erased", clean=False)

    def _type(self, draft, now):
        if not self._typed.startswith(draft) or draft != self._typed and self._stuck(now):
            return self._fail(now, "Tibia's chat took other letters than yours")
        if draft != self._typed:
            return None                     # it shows a moment later
        more = self.payload[len(draft):len(draft) + AT_ONCE]
        if not more:
            return self._go('check', now)
        self._typed, self._since = draft + more, now
        return self._keys(lambda controls: controls.type_text(more))

    def _check(self, draft, now):
        if draft == self.payload:
            self._go('sent', now)
            self._keys(lambda controls: controls.press('enter'))
        else:
            self._fail(now, "Tibia's chat took other letters than yours")

    def _sent(self, draft, now):
        if draft != self.payload:
            self.bot.listening.answered(self.job['text'], self.job['to'], now)
            how = f" {self.job['to']} privately" if self.job['to'] else ''
            self.bot.log(f"You answered{how} from the page: {self.job['text']}")
            self._go('clean', now)          # a private one leaves the name in the box
        elif self._stuck(now):
            self._fail(now, 'Tibia did not send it')

    def _clean(self, draft, now):
        if draft and not draft.startswith((SAY[0], TELL[0])):
            self._done('failed' if self.job['why'] else 'sent', self.job['why'])      # somebody types there: not ours to erase
        elif draft and draft != self._typed:
            self._typed, self._since = draft, now
            self._backspace(draft)
        elif not draft or self._stuck(now):
            self._done('failed' if self.job['why'] else 'sent', self.job['why'])

    def _done(self, state, why=None):
        self._step = None
        self.job = {**self.job, 'state': state, 'why': why}
        if state == 'failed':
            self.bot.log(f'Your answer was not sent: {why}')

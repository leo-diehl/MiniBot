"""Notice when somebody writes to you. Only reads; what happens then is up to the rules."""

from src.blocks.base import Block
from src.chat import ChatReader, Conversation, Message

LOOK_SECONDS = 2
SILENT_CASTS = 2            # casts of yours that did not show in the chat: it cannot hear
SHOW_SECONDS = 6            # a cast has this long to show


def names(text):
    """The names in a text with one on each line, or with commas between them."""
    return {name.strip().lower() for line in (text or '').split('\n') for name in line.split(',') if name.strip()}


class Listening(Block):
    name = 'listen'
    uses_hotkeys = False
    always_looks = True

    def __init__(self, bot, reader=None, conversation=None):
        super().__init__(bot)
        self.reader, self.conversation = reader or ChatReader(), conversation or Conversation()
        self.start_over()

    def start_over(self, casts=0):
        self.conversation.start_over()
        self.hears = None                   # None before the first look
        self.waiting = {}                   # {name: since when}, of those who wrote and got no answer
        self.waiting_at = None              # the same, the first of them, by the bot's clock
        self.staff = set()                  # gamemasters who wrote
        self.last_at = None                 # the last message, of anybody
        self.next_look = 0
        self._casts, self._silent_since = casts, None       # casts so far, when yours last showed

    def sync(self, values, now):
        if not self.bot.switched_on(self.name, values) and self.hears is not None:
            self.start_over(self.bot.record.all_casts)

    def back_in_game(self, now):
        if self.waiting:
            self.waiting_at = now           # you could not answer while logged out

    # --- what it hears

    def look(self, values, now):
        bot = self.bot
        if now < self.next_look or not bot.switched_on(self.name, values):
            return
        self.next_look = now + LOOK_SECONDS
        try:
            look = self.reader.read()
            messages = self.conversation.new(look) if look else []
            bot.errors.pop(self.name, None)
        except Exception as exc:
            self.hears = False
            bot.report_error(self.name, exc, now)
            return
        self._check_hearing(look, messages, now)
        ignored, texts = names(values.get('listen_ignore')), set(values.get('chat_messages') or ())
        self.waiting = {name: since for name, since in self.waiting.items() if name.lower() not in ignored}
        self.staff = {name for name in self.staff if name.lower() not in ignored}
        for message in messages:
            if message.spell or message.name.lower() in ignored:
                continue
            if not message.mine:
                self._written(message, now)
            elif message.text not in texts:      # else the bot said it
                self.waiting, self.last_at = {}, now
                self.bot.record.wrote(message)

    def _check_hearing(self, look, messages, now):
        """Each cast of yours shows in Local Chat. When they don't, another tab is open."""
        before, casts = self.hears, self.bot.record.all_casts
        if look is None or self.conversation.other_tab:
            self.hears = False
        elif any(message.mine for message in messages):
            self.hears, self._casts, self._silent_since = True, casts, None
        elif casts - self._casts >= SILENT_CASTS:
            if self._silent_since is None:
                self._silent_since = now
            elif now - self._silent_since >= SHOW_SECONDS:
                self.hears = False
        elif self.hears is None or before is False and self._silent_since is None:
            self.hears = True
        if self.hears is False and before:
            self.bot.log('Listening: your own casts no longer show in the chat. Is Local Chat open?')

    def _written(self, message, now):
        self.last_at = now
        if not self.waiting:
            self.waiting_at = now
        self.waiting.setdefault(message.name, self.bot.record.wrote(message))
        if message.staff:
            self.staff.add(message.name)
        how = {'private': ' privately', 'near': ' nearby'}.get(message.kind, '')
        who = f'{message.name} (gamemaster)' if message.staff else message.name
        self.bot.log(f'{who} wrote{how}: {message.text}')
        self.bot.incident(f'{message.name} wrote to you', 'written_to')

    def no_answer_needed(self):
        """You have seen it, and that is enough."""
        self.waiting, self.staff = {}, set()

    def answered(self, text, to, now):
        """You answered from the page. The chat shows it too, unless it cannot be read."""
        self.waiting, self.last_at = {}, now
        if not self.hears:
            self.bot.record.wrote(Message(self.conversation.me or 'You', text, mine=True, kind='sent' if to else 'near'))

    def unanswered(self):
        """For the interface: who waits, and since when (ms)."""
        return {'names': list(self.waiting), 'since': min(self.waiting.values())} if self.waiting else None

    # --- what it tells

    def readings(self, values, now):
        if not self.bot.switched_on(self.name, values) or self.hears is None:
            return {}
        known = {'chat_unheard': not self.hears}
        if self.hears or self.waiting:           # deaf is not the same as "nobody wrote"
            known['written_to'] = bool(self.waiting)
            known['unanswered_minutes'] = (now - self.waiting_at) / 60 if self.waiting else 0
        if self.hears or self.staff:
            known['staff_wrote'] = bool(self.staff)
        if self.last_at is not None and self.hears:
            known['quiet_minutes'] = (now - self.last_at) / 60
        return known

    def status(self, values, now):
        if not self.hears:
            return {'listen': "Can't hear: is Local Chat open in Tibia?" if self.hears is False else 'Not listening yet',
                    'listen_paused': self.hears is False}
        if self.last_at is None:
            return {'listen': 'Nobody wrote to you'}
        minutes = int((now - self.last_at) / 60)
        ago = 'just now' if not minutes else f'{minutes} min ago'
        # An answer from the page counts at once; its line comes when the chat shows it (2026-12-15).
        last = self.bot.record.chat[-1] if self.bot.record.chat else {'mine': True}
        return {'listen': f'You answered {ago}' if last['mine'] else f"{last['name']} wrote {ago}"}

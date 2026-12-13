"""Read Tibia's chat: who wrote what, to whom, in or out.

ChatReader reads, Conversation tells what is new, Message is one line of it. Nothing
here knows about blocks or phases, and nothing sends input.

Seen live on 2026-12-13 (Tibia for macOS):
- the lines of the open tab are text fields of the window in the accessibility
  tree, with their exact text ("18:15 Orla Venn [60]: adori gran mort") and place.
  They come just before the field "Type here to chat". Another app in front does
  not matter;
- they are in no order that can be trusted: after a switch of tabs the newest
  comes first. Their place on the screen tells it;
- their colour and the name of the tab are not in there. Colours are looked up in a
  picture of the window: nearby yellow, a private message light blue, one of yours
  purple. A private message shows in Local Chat, so that tab is enough;
- people in the Help channel look exactly like people nearby;
- "@Name@ text" sends one private message without opening a tab, and leaves
  "@Name@ " in the box.
"""

from dataclasses import dataclass
import re
import sys
import time

import numpy as np

from src.activity_messages import is_spell

INPUT = 'type here to chat'
COLOURS = {'near': (240, 240, 0), 'private': (96, 248, 248), 'sent': (160, 160, 255)}
COLOUR_DISTANCE = 60            # from one of those; anything else is not known
STAFF = re.compile(r'(GM|CM) ')   # how names of gamemasters and community managers begin
LINE = re.compile(r'(?:(?P<hour>\d\d):(?P<minute>\d\d)(?::\d\d)? )?(?P<name>[^:\[\]]{2,40}?)(?: \[(?P<level>\d+)\])?: (?P<text>.+)', re.DOTALL)
SMALL_WORDS = {'of', 'the', 'and', 'de', 'da', 'do', 'van', 'von', 'der', 'la', 'el'}
KEEP = 200                      # lines remembered to recognise the tab again
CALL_SECONDS = 0.2              # Tibia does not answer: give up this look


@dataclass(frozen=True)
class Row:
    text: str
    frame: tuple                # (x, y, width, height) in screen points


@dataclass(frozen=True)
class Look:
    me: str                     # the character, from the window title
    rows: tuple                 # the lines of the open tab, the newest last


@dataclass(frozen=True)
class Message:
    name: str
    text: str
    level: int = None
    mine: bool = False
    kind: str = None            # 'near', 'private', 'sent', or None when the colour is not known
    minute: int = None          # of the day, as the game wrote it

    @property
    def spell(self):
        return is_spell(self.text)

    @property
    def staff(self):
        return bool(STAFF.match(self.name))


def _is_name(words):
    """Is it somebody? "Loot of a rat: nothing" is not, and NPCs have no level either."""
    return all(word[:1].isupper() or word in SMALL_WORDS for word in words.split())


def parse(text, me='', kind=None):
    """The Message in a line, or None when nobody says it."""
    found = LINE.fullmatch(text.strip())
    if not found or not (found['level'] or _is_name(found['name'])):
        return None
    minute = int(found['hour']) * 60 + int(found['minute']) if found['hour'] else None
    return Message(found['name'], ' '.join(found['text'].split()), int(found['level']) if found['level'] else None,
                   found['name'] == me, kind, minute)


def colour_kind(image):
    """'near', 'private' or 'sent' by the colour of the letters in a picture of the line, or None."""
    pixels = np.asarray(image.convert('RGB')).reshape(-1, 3).astype(int)
    bright = pixels[pixels.max(axis=1) > 220]
    if not len(bright):
        return None
    colours, counts = np.unique(bright, axis=0, return_counts=True)
    most = colours[counts.argmax()]
    name, far = min(((name, np.abs(most - colour).sum()) for name, colour in COLOURS.items()), key=lambda found: found[1])
    return name if far <= COLOUR_DISTANCE else None


def after(before, now):
    """The lines of `now` that came after those of `before`; None when they have nothing in common.

    Both can reach further back than the other. Lines can repeat: the longest match counts.
    """
    best, at = 0, None
    for end in range(1, len(now) + 1):
        overlap = min(end, len(before))
        if overlap > best and before[-overlap:] == now[end - overlap:end]:
            best, at = overlap, end
    return None if at is None else now[at:]


class ChatReader:
    """read() is a Look at the open tab, or None when the chat cannot be read now."""

    def __init__(self):
        self._app = self._pid = None
        self._at = None             # where the input field was among the parts of the window

    @staticmethod
    def _get(element, name):
        import HIServices as AX
        error, value = AX.AXUIElementCopyAttributeValue(element, name, None)
        return value if error == 0 else None

    def _part(self, element):
        """(role, value, description, frame) of one part of the window."""
        import HIServices as AX
        error, found = AX.AXUIElementCopyMultipleAttributeValues(
            element, ['AXRole', 'AXValue', 'AXDescription', 'AXFrame'], 0, None)
        return found if error == 0 else (None, None, None, None)

    @staticmethod
    def _frame(value):
        found = re.findall(r'[xywh]:(-?[\d.]+)', str(value))
        return tuple(map(float, found)) if len(found) == 4 else None

    def _window(self):
        import AppKit
        import HIServices as AX
        if self._app is None or self._app.isTerminated():
            running = AppKit.NSRunningApplication.runningApplicationsWithBundleIdentifier_('com.tibia.client')
            self._app = running[0] if running else None
            if self._app is None:
                return None
        element = AX.AXUIElementCreateApplication(self._app.processIdentifier())
        AX.AXUIElementSetMessagingTimeout(element, CALL_SECONDS)
        return self._get(element, 'AXMainWindow') or next(iter(self._get(element, 'AXWindows') or ()), None)

    def read(self):
        if sys.platform != 'darwin':
            return None
        window = self._window()
        title = str(self._get(window, 'AXTitle') or '') if window is not None else ''
        if not title.startswith('Tibia - '):
            return None                         # logged out
        parts = self._get(window, 'AXChildren') or ()

        def is_input(index):
            role, _, description, _ = self._part(parts[index])
            return role == 'AXTextField' and str(description or '').strip().lower() == INPUT
        if self._at is None or self._at >= len(parts) or not is_input(self._at):
            self._at = next((index for index in range(len(parts)) if is_input(index)), None)
        if self._at is None:
            return None
        rows = []
        for index in range(self._at - 1, -1, -1):
            role, value, _, frame = self._part(parts[index])
            if role == 'AXTextField' and isinstance(value, str):
                frame = self._frame(frame)
                if value.strip() and frame:
                    rows.append(Row(value, frame))
            elif rows:
                break                           # the scroll bar and a button sit between the lines and the box
        return Look(title.removeprefix('Tibia - '), tuple(sorted(rows, key=lambda row: row.frame[1])))


def kind_of(row):
    """What the colour of this line on the screen says."""
    from src import window_capture
    window = window_capture.cached_game_window()
    image = window_capture.capture_window_area(row.frame, window.window_id)
    return colour_kind(image) if image is not None else None


class Conversation:
    """Feed it every Look; it answers with the Messages that are new."""

    def __init__(self, colour=None, wall=time.time):
        self.colour, self.wall = colour or kind_of, wall
        self.start_over()

    def start_over(self):
        """What is there at the first look is old."""
        self.me, self._known = None, None
        self.other_tab = False      # the lines have nothing in common with those before

    def _recent(self, row):
        """Written in the last minutes, as far as the game says when."""
        found = parse(row.text)
        if found is None or found.minute is None:
            return True
        clock = time.localtime(self.wall())
        return (clock.tm_hour * 60 + clock.tm_min - found.minute) % 1440 <= 2

    def _local(self, rows):
        """Casts show nowhere else."""
        found = (parse(row.text, self.me) for row in rows if self._recent(row))
        return any(message and message.mine and message.spell for message in found)

    def new(self, look):
        rows = look.rows
        texts = [row.text for row in rows]
        if look.me != self.me:
            self.start_over()
            self.me, self._known = look.me, texts
            return []
        if not texts:
            return []                   # an empty tab, or the chat of a fresh login
        if not self._known:
            fresh = [row for row in rows if self._recent(row)]
        else:
            added = after(self._known, texts)
            # More lines at once than fit on the screen does not happen here: it is another tab.
            self.other_tab = added is None and not self._local(rows)
            if self.other_tab:
                return []
            if added is None:           # this is Local Chat; the bot started while another tab was open
                fresh = [row for row in rows if self._recent(row)]
            else:
                fresh = rows[len(rows) - len(added):]
        self._known = (self._known + [row.text for row in fresh])[-KEEP:]
        found = []
        for row in fresh:
            message = parse(row.text, look.me)
            if message and not message.spell:
                try:
                    message = parse(row.text, look.me, self.colour(row))
                except Exception:
                    pass                # without its colour it is still a message
            if message:
                found.append(message)
        return found

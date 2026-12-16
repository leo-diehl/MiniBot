"""Click, press and type in Tibia from the page, as if you sat at this Mac.

The bot stands still from your first click until BotRunner.CONTROL_SECONDS after the last one.
Nothing stays pressed between two requests: a key held on the page is pressed and released
around each click or arrow, so a phone that loses its connection leaves no key down.

Only Tibia gets any of it: it is brought to the front first, and a click where another
window covers the game is refused. What you type is never logged.
"""

import time

import pyautogui

from src.blocks.answering import MOST, Unsendable, cleaned
from src.session_log import write_session_log
from src.web_server import Refused

ARROWS = ('up', 'down', 'left', 'right')
KEYS = (*ARROWS, 'enter', 'escape', 'backspace')
HELD = ('command', 'shift', 'alt')      # not Ctrl: macOS takes Ctrl+arrow itself, to change desktops
BUTTONS = ('left', 'right')
BUSY_SECONDS = 3            # the bot may be in the middle of a drag
FRONT_SECONDS = 1.5


class RemoteControl:
    def __init__(self, app, on_app, to_front, sleep=time.sleep):
        self.app, self.on_app, self.to_front, self.sleep = app, on_app, to_front, sleep

    def do(self, body):
        """{'do': 'click', 'x', 'y', 'button', 'held'}, {'do': 'key', 'key', 'held'} or {'do': 'text', 'text'}.

        x and y are parts of the window, from 0 to 1. It runs on the request's thread.
        """
        act, told = self._understood(body)
        self.on_app(self.app.hands_on)
        if not self.app.input_lock.acquire(timeout=BUSY_SECONDS):
            raise Refused('The bot is in the middle of something. Try again in a moment')
        try:
            self._front()
            act()
            write_session_log(f'Control: {told}')
        except pyautogui.FailSafeException:
            raise Refused("The Mac's pointer is in a corner of the screen, which stops all input") from None
        except RuntimeError as exc:
            raise Refused(str(exc)) from None
        finally:
            self.app.input_lock.release()
        self.on_app(self.app.hands_on)
        return {}

    def _understood(self, body):
        kind, held = body.get('do'), body.get('held') or []
        if not isinstance(held, list) or any(key not in HELD for key in held):
            raise Refused('That key cannot be held')
        held = [key for key in HELD if key in held]
        features, controls = self.app.feature_manager, self.app.feature_manager.controls
        if kind == 'click':
            x, y, button = body.get('x'), body.get('y'), body.get('button')
            if button not in BUTTONS or not all(
                    isinstance(n, (int, float)) and not isinstance(n, bool) and 0 <= n <= 1 for n in (x, y)):
                raise Refused('That is not a place in the game')
            return lambda: features.click_window(x, y, button, held), '+'.join([*held, f'{button} click'])
        if kind == 'key':
            key = body.get('key')
            if key not in KEYS or held and key not in ARROWS:
                raise Refused('That key cannot be pressed from here')
            return lambda: controls.hotkey(*held, key) if held else controls.press(key), '+'.join([*held, key])
        if kind == 'text' and isinstance(body.get('text'), str):
            return lambda: self._type(body['text']), 'typed text'
        raise Refused('MiniBot did not understand that')

    def _front(self):
        if self.on_app(self.app.game_in_front):
            return
        self.to_front()
        deadline = time.monotonic() + FRONT_SECONDS
        while not self.on_app(self.app.game_in_front):
            if time.monotonic() >= deadline:
                raise Refused('macOS did not bring Tibia to the front')
            self.sleep(0.05)
        self.sleep(0.15)            # its window takes the keys a moment later

    def _type(self, text):
        """Only into a text field: anywhere else the letters would be hotkeys."""
        context = self.on_app(self.app.look_at_game)
        if not context.focused or not (context.chat_ready or context.text_field):
            raise Refused('No text field in Tibia has the focus. Turn Chat on, or tap the field first')
        if context.chat_ready:
            try:
                text = cleaned(text)
            except Unsendable as exc:
                raise Refused(str(exc)) from None
        elif not text or len(text) > MOST or not text.isprintable():
            raise Refused(f'Write 1 to {MOST} letters')
        self.app.feature_manager.controls.type_text(text)

"""Explicit macOS key flags: arrow-key flags must never leak into hotkeys."""

import sys
import time

import pyautogui

from src.session_log import write_session_log


class GameKeyboard:
    def __init__(self, native=None, mapping=None, sleep=time.sleep, trace=write_session_log):
        self.native = native
        self.is_mac = native is not None or sys.platform == 'darwin'
        self.mapping = mapping
        self.sleep, self.trace = sleep, trace
        self.source = None
        self.held = set()

    def _load_native(self):
        if self.native is None:
            import Quartz
            self.native = Quartz
        if self.mapping is None:
            self.mapping = pyautogui.platformModule.keyboardMapping
        if self.source is None:
            self.source = self.native.CGEventSourceCreate(self.native.kCGEventSourceStatePrivate)
            if self.source is None:
                raise RuntimeError('Could not create an isolated keyboard event source')

    def _flags(self):
        q = self.native
        masks = {
            'command': q.kCGEventFlagMaskCommand,
            'ctrl': q.kCGEventFlagMaskControl, 'ctrlleft': q.kCGEventFlagMaskControl,
            'ctrlright': q.kCGEventFlagMaskControl,
            'shift': q.kCGEventFlagMaskShift, 'shiftleft': q.kCGEventFlagMaskShift,
            'shiftright': q.kCGEventFlagMaskShift,
            'alt': q.kCGEventFlagMaskAlternate, 'altleft': q.kCGEventFlagMaskAlternate,
            'altright': q.kCGEventFlagMaskAlternate, 'option': q.kCGEventFlagMaskAlternate,
            'optionleft': q.kCGEventFlagMaskAlternate, 'optionright': q.kCGEventFlagMaskAlternate,
        }
        flags = 0
        for key in self.held:
            flags |= int(masks.get(key, 0))
        return flags

    def _event(self, key, down):
        self._load_native()
        code = self.mapping.get(key)
        if code is None:
            raise ValueError(f'Unsupported macOS game key: {key}')
        q = self.native
        event = q.CGEventCreateKeyboardEvent(self.source, code, down)
        if event is None:
            raise RuntimeError(f'Could not create keyboard event for {key}')
        flags = self._flags()
        if down and key in ('left', 'right', 'up', 'down', 'home', 'end', 'pageup', 'pagedown', 'pgup', 'pgdn'):
            flags |= q.kCGEventFlagMaskSecondaryFn | q.kCGEventFlagMaskNumericPad
        elif down and key.startswith('f') and key[1:].isdigit():
            flags |= q.kCGEventFlagMaskSecondaryFn
        # CGEventCreateKeyboardEvent otherwise inherits session flags. In our
        # incident log, NumericPad stayed set after Cmd+arrow and contaminated F11.
        q.CGEventSetFlags(event, flags)
        return event

    def _post(self, key, down):
        event = self._event(key, down)
        q = self.native
        flags = int(q.CGEventGetFlags(event))
        q.CGEventPost(q.kCGHIDEventTap, event)
        self.trace(f'Keyboard: key={key} edge={"down" if down else "up"} flags=0x{flags:x} backend=Quartz')

    def keyDown(self, key):
        key = key.lower()
        if not self.is_mac:
            return pyautogui.keyDown(key)
        pyautogui.failSafeCheck()
        self.held.add(key)
        self._post(key, True)

    def keyUp(self, key):
        key = key.lower()
        if not self.is_mac:
            return pyautogui.keyUp(key)
        # Always allow release, including after fail-safe/input errors.
        self.held.discard(key)
        self._post(key, False)

    def press(self, key):
        if not self.is_mac:
            return pyautogui.press(key)
        try:
            self.keyDown(key)
            self.sleep(0.05)
        finally:
            self.keyUp(key)

    def hotkey(self, *keys):
        if not self.is_mac:
            return pyautogui.hotkey(*keys)
        pressed = []
        try:
            for key in keys:
                pressed.append(key)
                self.keyDown(key)
                self.sleep(0.01)
            self.sleep(0.05)
        finally:
            failure = None
            for key in reversed(pressed):
                try:
                    self.keyUp(key)
                except Exception as exc:
                    failure = failure or exc
            if failure is not None:
                raise failure

    def write(self, text):
        if not self.is_mac:
            return pyautogui.write(text)
        for character in text:
            if pyautogui.isShiftCharacter(character):
                self.hotkey('shift', character.lower())
            else:
                self.press(character)

    def type_text(self, text):
        """Any letters, whatever the keyboard layout. Only for a text field: no hotkey sees a key in this."""
        if not self.is_mac:
            return pyautogui.write(text)
        pyautogui.failSafeCheck()
        self._load_native()
        q = self.native
        for character in text:
            for down in (True, False):
                event = q.CGEventCreateKeyboardEvent(self.source, 0, down)
                if event is None:
                    raise RuntimeError('Could not create a keyboard event for text')
                q.CGEventSetFlags(event, 0)
                q.CGEventKeyboardSetUnicodeString(event, len(character.encode('utf-16-le')) // 2, character)
                q.CGEventPost(q.kCGHIDEventTap, event)
            self.sleep(0.01)

    def release_owned_keys(self):
        for key in tuple(self.held):
            try:
                self.keyUp(key)
            except Exception as exc:
                self.trace(f'Keyboard release failed: key={key}; error={exc}')

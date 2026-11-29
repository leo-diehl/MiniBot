"""Reproduce inherited arrow flags and keep them out of subsequent F-key events."""

from unittest.mock import Mock

import pytest

from src.game_keyboard import GameKeyboard


class QuartzEvents:
    kCGEventFlagMaskCommand = 0x100000
    kCGEventFlagMaskControl = 0x40000
    kCGEventFlagMaskShift = 0x20000
    kCGEventFlagMaskAlternate = 0x80000
    kCGEventFlagMaskNumericPad = 0x200000
    kCGEventFlagMaskSecondaryFn = 0x800000
    kCGEventSourceStatePrivate = -1
    kCGHIDEventTap = 0

    def __init__(self):
        self.flags = 0
        self.posted = []

    def CGEventSourceCreate(self, state):
        assert state == self.kCGEventSourceStatePrivate
        return object()

    def CGEventCreateKeyboardEvent(self, source, code, down):
        flags = self.flags
        if code in (123, 124, 125, 126):
            flags |= self.kCGEventFlagMaskNumericPad | self.kCGEventFlagMaskSecondaryFn
        if code == 55:
            flags = flags | self.kCGEventFlagMaskCommand if down else flags & ~self.kCGEventFlagMaskCommand
        return dict(code=code, down=down, flags=flags)

    def CGEventSetFlags(self, event, flags):
        event['flags'] = flags

    def CGEventGetFlags(self, event):
        return event['flags']

    def CGEventPost(self, tap, event):
        self.flags = event['flags']
        self.posted.append(event.copy())


@pytest.fixture
def keyboard(monkeypatch):
    monkeypatch.setattr('src.game_keyboard.pyautogui.failSafeCheck', lambda: None)
    native = QuartzEvents()
    mapping = dict(command=55, shift=56, ctrl=59, left=123, up=126,
                   f9=101, f10=109, f11=103, s=1, **{'#': 20, ' ': 49})
    controls = GameKeyboard(native=native, mapping=mapping, sleep=Mock(), trace=Mock())
    return controls, native


def test_legacy_inherited_arrow_flags_explain_keypad_f11_but_new_backend_clears_them(keyboard):
    controls, native = keyboard
    for code, down in [(55, True), (126, True), (126, False), (55, False), (103, True)]:
        event = native.CGEventCreateKeyboardEvent(None, code, down)
        native.CGEventPost(0, event)
    assert native.posted[-1]['flags'] & native.kCGEventFlagMaskNumericPad
    native.posted.clear()
    controls.press('f11')
    assert native.posted[0]['flags'] == native.kCGEventFlagMaskSecondaryFn
    assert native.posted[1]['flags'] == 0
    assert not controls.held


def test_command_arrow_then_ring_food_and_rune_have_no_leaked_modifiers(keyboard):
    controls, native = keyboard
    controls.keyDown('command')
    controls.press('left')
    controls.keyUp('command')
    assert native.posted[-1]['flags'] == 0
    for key in ('f9', 'f10', 'f11'):
        controls.press(key)
        assert native.posted[-2]['flags'] == native.kCGEventFlagMaskSecondaryFn
        assert native.posted[-1]['flags'] == 0
    assert not controls.held


def test_local_chat_prefix_releases_shift_and_does_not_inherit_arrow_flags(keyboard):
    controls, native = keyboard
    native.flags = native.kCGEventFlagMaskNumericPad | native.kCGEventFlagMaskSecondaryFn
    controls.write('#s ')
    hash_down = next(event for event in native.posted if event['code'] == 20 and event['down'])
    assert hash_down['flags'] == native.kCGEventFlagMaskShift
    s_down = next(event for event in native.posted if event['code'] == 1 and event['down'])
    assert s_down['flags'] == 0
    assert native.flags == 0
    assert not controls.held


def test_keys_are_released_even_when_a_chord_is_interrupted(keyboard):
    controls, native = keyboard
    controls.sleep.side_effect = [None, RuntimeError('interrupted')]
    with pytest.raises(RuntimeError, match='interrupted'):
        controls.hotkey('command', 'up')
    assert not controls.held
    assert native.posted[-1] == dict(code=55, down=False, flags=0)


def test_stop_releases_only_keys_owned_by_the_bot(keyboard):
    controls, native = keyboard
    controls.keyDown('command')
    controls.release_owned_keys()
    assert native.flags == 0 and not controls.held
    count = len(native.posted)
    controls.release_owned_keys()
    assert len(native.posted) == count

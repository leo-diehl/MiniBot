"""Tibia's game hotkeys must not depend on chat's accessibility text value."""

from types import SimpleNamespace
import sys
from unittest.mock import Mock

import pytest

from src.game_context import GameContext, GameObserver, classify_game_focus
from src.session_activity import SessionActivity


@pytest.mark.parametrize('enabled,value', [(True, None), (False, None), (False, ''), (True, '')])
def test_main_chat_field_does_not_block_rune_or_ring_hotkeys(enabled, value):
    game, chat, draft = classify_game_focus('Tibia - Test', 'AXTextField', 'Type here to chat', enabled, value)
    assert game
    assert chat == (enabled and isinstance(value, str))
    assert draft == ''


def test_missing_focused_element_does_not_block_main_game_window():
    assert classify_game_focus('Tibia - Test', None, None, None, None) == (True, False, '')


@pytest.mark.parametrize('title,role,description', [
    ('Options', 'AXTextField', 'Type here to chat'),
    ('Tibia - Test', 'AXTextField', 'Search'),
    ('Tibia - Test', 'AXTextArea', 'Hotkey text'),
    (None, None, None),
])
def test_dialogs_other_fields_and_missing_window_still_block_game_hotkeys(title, role, description):
    assert not classify_game_focus(title, role, description, True, '')[0]


def test_poll_separates_unreadable_chat_from_game_and_activity_readiness(monkeypatch):
    attributes = {
        ('app', 'focused_element'): 'chat', ('app', 'focused_window'): 'window',
        ('window', 'title'): 'Tibia - Test', ('chat', 'role'): 'AXTextField',
        ('chat', 'description'): 'Type here to chat', ('chat', 'enabled'): True,
        ('chat', 'value'): None,
    }
    appkit = SimpleNamespace(
        NSWorkspace=SimpleNamespace(sharedWorkspace=lambda: SimpleNamespace(
            frontmostApplication=lambda: SimpleNamespace(bundleIdentifier=lambda: 'com.tibia.client',
                                                         processIdentifier=lambda: 123))),
        NSEvent=SimpleNamespace(modifierFlags=lambda: 0),
    )
    ax = SimpleNamespace(
        AXUIElementCreateApplication=lambda pid: 'app', AXUIElementSetMessagingTimeout=Mock(),
        AXUIElementCopyAttributeValue=lambda element, key, out: (0, attributes.get((element, key))),
        kAXFocusedUIElementAttribute='focused_element', kAXFocusedWindowAttribute='focused_window',
        kAXTitleAttribute='title', kAXRoleAttribute='role', kAXDescriptionAttribute='description',
        kAXEnabledAttribute='enabled', kAXValueAttribute='value',
    )
    monkeypatch.setattr(sys, 'platform', 'darwin')
    monkeypatch.setitem(sys.modules, 'AppKit', appkit)
    monkeypatch.setitem(sys.modules, 'HIServices', ax)
    observer = GameObserver(clock=lambda: 100)
    observer.monitor = SimpleNamespace(start=Mock(), available=True, last_user_input=0, detail='')
    context = observer.poll()
    assert context.focused and context.turn_ready
    assert not context.chat_ready and not context.activity_ready
    assert 'value_readable=False' in context.focus_summary()
    assert SessionActivity.blocked(context, 100) is not None
    attributes[('chat', 'value')] = ''
    context = observer.poll()
    assert context.turn_ready and context.chat_ready and context.activity_ready
    assert SessionActivity.blocked(context, 100, chat=True) is None


def test_focus_diagnostics_do_not_include_chat_draft_contents():
    summary = GameContext(chat_draft='private message').focus_summary()
    assert 'private message' not in summary
    assert 'draft_length=15' in summary

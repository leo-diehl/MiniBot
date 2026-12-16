"""Read-only macOS focus, chat-field, and physical-input observations.

No pynput keyboard listener is used: its layout lookup can crash off the main
queue. The event tap reads event types/source PIDs only, never keyboard layouts.
"""

from dataclasses import dataclass
import os
import sys
import threading
import time


@dataclass(frozen=True)
class GameContext:
    observed_at: float = 0
    focused: bool = False
    input_monitoring: bool = False
    last_user_input: float = 0
    chat_ready: bool = False
    chat_draft: str = ''
    detail: str = 'Waiting for game context'
    turn_ready: bool = False
    foreground_app: str = ''
    window_title: str = ''
    focus_detail: str = ''
    activity_ready: bool = True
    text_field: bool = False         # some text field has the focus, the chat or another

    def focus_summary(self):
        """Describe readiness without logging the player's chat draft."""
        return (f'app={self.foreground_app or "unknown"}; game={self.focused}; '
                f'window={self.window_title!r}; game_input={self.turn_ready}; '
                f'chat_input={self.chat_ready}; draft_length={len(self.chat_draft)}; '
                f'{self.focus_detail}; detail={self.detail}')


def classify_game_focus(title, role, description, enabled, value):
    """Chat's accessibility value is required for typing, not game hotkeys."""
    text_field = role in ('AXTextField', 'AXTextArea')
    chat_field = text_field and str(description or '').strip().lower() == 'type here to chat'
    chat_ready = chat_field and bool(enabled) and isinstance(value, str)
    game_ready = bool(title and str(title).startswith('Tibia - ') and
                      (not text_field or chat_field))
    return game_ready, chat_ready, value if chat_ready else ''


class MacInputMonitor:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.last_user_input = clock()
        self.available = False
        self.detail = 'Input monitoring not started'
        self._stop = threading.Event()
        self._thread = None
        self._pid = os.getpid()

    def record_source(self, source_pid):
        if source_pid != self._pid:
            self.last_user_input = self.clock()

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        if sys.platform != 'darwin':
            self.detail = 'Session activity currently requires macOS'
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def close(self):
        self._stop.set()

    def _run(self):
        import Quartz as Q
        tap = source = loop = None
        try:
            types = (Q.kCGEventKeyDown, Q.kCGEventFlagsChanged, Q.kCGEventMouseMoved,
                     Q.kCGEventLeftMouseDown, Q.kCGEventRightMouseDown,
                     Q.kCGEventOtherMouseDown, Q.kCGEventScrollWheel)
            mask = sum(1 << event_type for event_type in types)

            def callback(proxy, event_type, event, refcon):
                if event_type in (Q.kCGEventTapDisabledByTimeout, Q.kCGEventTapDisabledByUserInput):
                    Q.CGEventTapEnable(tap, True)
                else:
                    self.record_source(Q.CGEventGetIntegerValueField(event, Q.kCGEventSourceUnixProcessID))
                return event

            tap = Q.CGEventTapCreate(Q.kCGSessionEventTap, Q.kCGHeadInsertEventTap,
                                     Q.kCGEventTapOptionListenOnly, mask, callback, None)
            if tap is None:
                self.detail = 'Input monitoring unavailable; check macOS permissions'
                return
            source = Q.CFMachPortCreateRunLoopSource(None, tap, 0)
            loop = Q.CFRunLoopGetCurrent()
            Q.CFRunLoopAddSource(loop, source, Q.kCFRunLoopDefaultMode)
            Q.CGEventTapEnable(tap, True)
            self.available = True
            self.detail = ''
            while not self._stop.is_set():
                Q.CFRunLoopRunInMode(Q.kCFRunLoopDefaultMode, 0.1, False)
        except Exception as exc:
            self.detail = f'Input monitoring unavailable: {exc}'
        finally:
            self.available = False
            if tap is not None:
                Q.CGEventTapEnable(tap, False)
                Q.CFMachPortInvalidate(tap)
            if source is not None and loop is not None:
                Q.CFRunLoopRemoveSource(loop, source, Q.kCFRunLoopDefaultMode)


class GameObserver:
    """Poll on Tk's main thread; publish an immutable snapshot to the runner."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.monitor = MacInputMonitor(clock)
        self.context = GameContext()

    @staticmethod
    def _attribute(AX, element, name):
        error, value = AX.AXUIElementCopyAttributeValue(element, name, None)
        return value if error == 0 else None

    def poll(self):
        now = self.clock()
        if sys.platform != 'darwin':
            self.context = GameContext(observed_at=now, detail='Session activity currently requires macOS')
            return self.context
        self.monitor.start()
        try:
            import AppKit
            import HIServices as AX
            app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
            foreground = str(app.bundleIdentifier() or '') if app is not None else ''
            focused = foreground == 'com.tibia.client'
            ready, draft, detail, turn_ready = False, '', 'Tibia is not focused', False
            activity_ready = text_field = False
            title, focus_detail = '', ''
            if focused:
                application = AX.AXUIElementCreateApplication(app.processIdentifier())
                AX.AXUIElementSetMessagingTimeout(application, 0.1)
                element = self._attribute(AX, application, AX.kAXFocusedUIElementAttribute)
                window = self._attribute(AX, application, AX.kAXFocusedWindowAttribute)
                title = self._attribute(AX, window, AX.kAXTitleAttribute) if window is not None else ''
                role = description = enabled = value = None
                if element is not None:
                    role = self._attribute(AX, element, AX.kAXRoleAttribute)
                    description = self._attribute(AX, element, AX.kAXDescriptionAttribute) or ''
                    enabled = self._attribute(AX, element, AX.kAXEnabledAttribute)
                    value = self._attribute(AX, element, AX.kAXValueAttribute)
                # Qt can omit the chat value, disable Chat Off's field, or omit
                # the focused element. None of those makes game hotkeys unsafe.
                turn_ready, ready, draft = classify_game_focus(title, role, description, enabled, value)
                activity_ready = turn_ready and (role not in ('AXTextField', 'AXTextArea') or ready)
                text_field = role in ('AXTextField', 'AXTextArea') and enabled is not False and enabled != 0
                focus_detail = (f'role={role}; field={description!r}; enabled={enabled}; '
                                f'value_readable={isinstance(value, str)}; '
                                f'modifiers=0x{int(AppKit.NSEvent.modifierFlags()):x}')
                detail = '' if ready else 'Turn Chat On and focus its empty input'
            if not self.monitor.available:
                detail = self.monitor.detail
            self.context = GameContext(now, focused, self.monitor.available,
                                       self.monitor.last_user_input, ready, draft, detail, turn_ready,
                                       foreground, str(title or ''), focus_detail,
                                       activity_ready, text_field)
        except Exception as exc:
            self.context = GameContext(observed_at=now, detail=f'Game context unavailable: {exc}')
        return self.context

    def close(self):
        self.monitor.close()
        self.context = GameContext(detail='Input monitoring stopped')

"""Incident reports: when something goes wrong, keep what is needed to see why.

An incident writes, under debug/incidents/:
- <time>_<kind>.png  a screenshot of the Tibia window (the main screen if the
  game window is gone), so the game state at that moment can be seen;
- <time>_<kind>.txt  the reason, the bot's state and the last session.log lines.

The same kind of incident is reported once per REPEAT_SECONDS (repeats only go
to session.log) and only the newest KEEP reports are kept, so a long outage
cannot fill the disk.

Also here: crash logging for the whole app (uncaught exceptions in any thread
or Tk callback, hard crashes via faulthandler) and GameWatch, which notices
Tibia leaving the game, closing or restarting.
"""

import atexit
import faulthandler
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime

from src.session_log import LOG_PATH, write_session_log

INCIDENT_DIR = LOG_PATH.parent / 'incidents'
CRASH_LOG = LOG_PATH.parent / 'crash.log'
KEEP = 60
REPEAT_SECONDS = 300
GAME_OWNER = 'Tibia'

_last = {}
_lock = threading.Lock()


def _slug(text):
    return re.sub(r'[^a-z0-9]+', '_', text.lower()).strip('_')[:40] or 'incident'


def _log_tail(lines=200):
    try:
        with open(LOG_PATH, encoding='utf-8', errors='replace') as f:
            return [line.rstrip('\n') for line in f.readlines()[-lines:]]
    except OSError:
        return ['(session.log unavailable)']


def capture_game(path):
    """Screenshot the Tibia window, or the main screen when the window is gone.

    Returns the path written, or None.
    """
    from src.window_capture import find_game_window
    window = None
    try:
        window = find_game_window()
    except Exception:
        pass
    command = (['screencapture', '-x', '-o', '-l', str(window.window_id), str(path)] if window
               else ['screencapture', '-x', '-m', str(path)])
    try:
        subprocess.run(command, check=True, timeout=20, capture_output=True)
    except Exception as exc:
        write_session_log(f'Incident screenshot failed: {exc!r}')
        return None
    return str(path) if os.path.exists(path) else None


def _prune(keep=KEEP):
    reports = sorted(INCIDENT_DIR.glob('*.txt'))
    for old in reports[:-keep]:
        for suffix in ('.txt', '.png'):
            try:
                old.with_suffix(suffix).unlink()
            except OSError:
                pass


def report(reason, details=None, kind=None, background=True, clock=time.monotonic, capture=None):
    """Record an incident. Returns the report path (without suffix), or None for a repeat.

    background=True keeps the bot loop responsive (a window capture can take
    seconds); use False when the process is about to end.
    """
    kind = kind or reason
    with _lock:
        now = clock()
        if now - _last.get(kind, float('-inf')) < REPEAT_SECONDS:
            write_session_log(f'Incident again (no new report within {REPEAT_SECONDS // 60} min): {reason}')
            return None
        _last[kind] = now
    base = INCIDENT_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{_slug(kind)}"
    write_session_log(f'INCIDENT: {reason} -> {base}.txt')

    def work():
        try:
            INCIDENT_DIR.mkdir(parents=True, exist_ok=True)
            shot = (capture or capture_game)(base.with_suffix('.png'))
            text = [f'{datetime.now():%Y-%m-%d %H:%M:%S} {reason}', f'screenshot: {shot or "none"}']
            if details is not None:
                text += ['', json.dumps(details, indent=2, sort_keys=True, default=str)]
            text += ['', '--- last session.log lines ---'] + _log_tail()
            base.with_suffix('.txt').write_text('\n'.join(text) + '\n', encoding='utf-8')
            _prune()
        except Exception as exc:
            write_session_log(f'Incident report failed: {exc!r}')

    if background:
        threading.Thread(target=work, name='incident-report', daemon=True).start()
    else:
        work()
    return base


# --- crash logging -----------------------------------------------------------

_crash_file = None


def install_crash_logging(app=None):
    """Log every uncaught error with its traceback, and hard crashes to crash.log.

    "MiniBot started" without a later "MiniBot closed" in session.log means the
    process died without closing: look in crash.log and debug/incidents/.
    """
    global _crash_file
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    # faulthandler writes Python stacks on segfaults/aborts, which no except clause sees.
    _crash_file = open(CRASH_LOG, 'a', encoding='utf-8')
    _crash_file.write(f'\n=== MiniBot started {datetime.now():%Y-%m-%d %H:%M:%S} pid {os.getpid()} ===\n')
    _crash_file.flush()
    faulthandler.enable(file=_crash_file, all_threads=True)

    def log_uncaught(where, exc_type, exc, tb, fatal):
        text = ''.join(traceback.format_exception(exc_type, exc, tb))
        write_session_log(f'UNCAUGHT ERROR in {where}:\n{text}')
        report(f'Uncaught error in {where}: {exc_type.__name__}: {exc}', {'traceback': text},
               kind=f'error_{where}', background=not fatal)

    previous_hook = sys.excepthook

    def excepthook(exc_type, exc, tb):
        if not issubclass(exc_type, KeyboardInterrupt):
            log_uncaught('main thread', exc_type, exc, tb, fatal=True)
        previous_hook(exc_type, exc, tb)

    def thread_hook(args):
        if args.exc_type is not SystemExit:
            name = args.thread.name if args.thread else 'thread'
            log_uncaught(name, args.exc_type, args.exc_value, args.exc_traceback, fatal=False)

    sys.excepthook = excepthook
    threading.excepthook = thread_hook
    global _log_uncaught
    _log_uncaught = log_uncaught
    if app is not None:
        watch_tk(app)

    from version import __version__ as version
    write_session_log(f'MiniBot started: version {version}, pid {os.getpid()}, Python {sys.version.split()[0]}, '
                      f'{sys.platform}')
    atexit.register(lambda: write_session_log('MiniBot process exiting'))


_log_uncaught = None


def watch_tk(app):
    """Tk swallows errors in callbacks (prints them to a terminal nobody watches): log them."""
    if _log_uncaught is not None:
        app.report_callback_exception = lambda exc_type, exc, tb: _log_uncaught('GUI', exc_type, exc, tb, fatal=False)


def dump_stacks(reason):
    """Write every thread's current stack to session.log (for a frozen bot)."""
    frames = sys._current_frames()
    parts = [f'{reason}; stacks of {len(frames)} threads:']
    names = {t.ident: t.name for t in threading.enumerate()}
    for ident, frame in frames.items():
        parts.append(f'--- {names.get(ident, ident)} ---\n' + ''.join(traceback.format_stack(frame)))
    write_session_log('\n'.join(parts))


# --- game watch --------------------------------------------------------------

def game_state(window_list=None):
    """{'pid', 'title', 'in_game'} of Tibia's biggest on-screen window, or None.

    In game the window title is "Tibia - <character>"; the login screen and the
    crash report window are titled just "Tibia".
    """
    if window_list is None:
        import Quartz as Q
        window_list = Q.CGWindowListCopyWindowInfo(
            Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements, Q.kCGNullWindowID)
    best = None
    for info in window_list:
        if info.get('kCGWindowOwnerName') != GAME_OWNER or info.get('kCGWindowLayer') != 0:
            continue
        bounds = info['kCGWindowBounds']
        area = float(bounds['Width']) * float(bounds['Height'])
        if best is None or area > best[0]:
            best = (area, info)
    if best is None:
        return None
    title = str(best[1].get('kCGWindowName') or '')
    return {'pid': int(best[1].get('kCGWindowOwnerPID', 0)), 'title': title, 'in_game': title.startswith('Tibia - ')}


def bring_game_to_front():
    """Returns whether macOS did it; None when Tibia is not open."""
    state = game_state()
    if state is None:
        return None
    import AppKit
    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(state['pid'])
    if app is None:
        return False
    return bool(app.isActive() or app.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps))


class GameWatch:
    """Turn successive game states into incidents: logged out, client gone, client restarted."""

    def __init__(self):
        self.state = 'unknown'
        self.previous = None
        self.last_pid = None    # last client process seen, even across a moment with no window

    def update(self, state):
        """Returns an incident reason when the game was lost, else None. Logs every change."""
        previous, self.previous = self.previous, state
        last_pid = self.last_pid
        if state:
            self.last_pid = state['pid']
        if previous is None and self.state == 'unknown':
            self.state = 'seen'
            write_session_log(f'Game watch: {describe(state)}')
            return None
        if _same(previous, state):
            return None
        write_session_log(f'Game watch: {describe(previous)} -> {describe(state)}')
        if state and last_pid is not None and last_pid != state['pid']:
            return f"Tibia client restarted (pid {last_pid} -> {state['pid']}): it crashed or was relaunched"
        if previous and previous['in_game'] and state is None:
            return 'Tibia game window disappeared: client closed, crashed or minimised'
        if previous and previous['in_game'] and state and not state['in_game']:
            return f"Tibia left the game (window now {state['title']!r}): logged out, kicked or disconnected"
        return None


def _same(a, b):
    if a is None or b is None:
        return a is b
    return a['pid'] == b['pid'] and a['in_game'] == b['in_game']


def describe(state):
    if state is None:
        return 'no Tibia window on screen'
    return f"pid {state['pid']} {'in game' if state['in_game'] else 'not in game'} ({state['title']!r})"

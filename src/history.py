"""Past sessions and incidents, as the History page shows them (web/src/model/history.ts).

A session is written to debug/sessions/<start>.json while it runs and when it
ends, so one that was cut off by a crash is there too. Incidents are the reports
src/incidents.py already writes.
"""

from datetime import datetime
from functools import lru_cache
import json
import os
from pathlib import Path
import re

from src import incidents, session_log

KEEP = 100
SESSIONS = 'sessions'
NOISE = ('Keyboard: ', 'Scheduler: ', 'Ring detection: ', 'Game focus: ', 'Config')
STAMP = re.compile(r'(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3}) (.*)')
REPORT = re.compile(r'\d{8}_\d{6}_[a-z0-9_]+')


def _sessions():
    return session_log.LOG_PATH.parent / SESSIONS


def _saved(folder, pattern):
    return sorted(folder.glob(pattern)) if folder.is_dir() else []


# --- sessions ---------------------------------------------------------------

def as_past(record, now=None):
    """A SessionRecord in the form of `Past` in the interface. Without an end it was still running."""
    end = record.track[-1]['to']
    return {'id': str(record.started_at), 'start': record.started_at, 'end': end, 'savedAt': now or record._now(),
            'runes': record.runes, 'casts': record.casts, 'mana': record.mana_spent,
            'why': record.ended['title'] if record.ended else '', 'character': record.ended['character'] if record.ended else '',
            'track': record.track, 'events': record.events, 'chat': record.chat}


def save(record):
    folder = _sessions()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f'{record.started_at}.json'
        path.with_suffix('.part').write_text(json.dumps(as_past(record)), encoding='utf-8')
        os.replace(path.with_suffix('.part'), path)
        for old in _saved(folder, '*.json')[:-KEEP]:
            old.unlink()
    except OSError as exc:
        session_log.write_session_log(f'Session could not be saved for History: {exc}')


def sessions(running=None):
    """Newest first. `running`: the start of the session that is on, which has no end yet."""
    found = []
    for path in reversed(_saved(_sessions(), '*.json')):
        try:
            past = json.loads(path.read_text(encoding='utf-8'))
            if past['end'] is None and past['start'] != running:
                # MiniBot went away in the middle of it.
                past.update(end=past['savedAt'], why='MiniBot closed or crashed',
                            character='Check whether your character is still logged in.')
                past['track'][-1]['to'] = past['savedAt']
        except (OSError, ValueError, KeyError, IndexError):
            continue
        found.append(past)
    return found


# --- incidents --------------------------------------------------------------

@lru_cache(maxsize=200)
def _incident(path):
    text = path.read_text(encoding='utf-8', errors='replace')
    first, _, rest = text.partition('\n')
    at, title = datetime.strptime(first[:19], '%Y-%m-%d %H:%M:%S'), first[20:]
    try:
        details = json.loads(rest[rest.index('{'):rest.index('--- last session.log lines ---')])
    except ValueError:
        details = {}

    def detail(*names):
        value = details
        for name in names:
            value = value.get(name) if isinstance(value, dict) else None
        return value
    return {'id': path.stem, 'at': round(at.timestamp() * 1000), 'title': title, 'kind': path.stem[16:],
            'phase': detail('flow', 'label') or '', 'mana': detail('mana', 'value'), 'soul': detail('soul', 'value'),
            'picture': path.with_suffix('.png').is_file()}


def incident_list():
    """Newest first."""
    found = []
    for path in reversed(_saved(incidents.INCIDENT_DIR, '*.txt')):
        try:
            found.append(_incident(path))
        except (OSError, ValueError):
            continue
    return found


def incident_picture(name):
    """The PNG of one report, or None."""
    path = Path(incidents.INCIDENT_DIR) / f'{name}.png'
    return path.read_bytes() if REPORT.fullmatch(name) and path.is_file() else None


def version():
    """Changes when there is something new to show."""
    return '/'.join(str(folder.stat().st_mtime_ns) if folder.is_dir() else '-'
                    for folder in (_sessions(), Path(incidents.INCIDENT_DIR)))


# --- the log ----------------------------------------------------------------

def log_between(start, end):
    """[{at, text}] from session.log between two moments (ms), without the technical lines. Oldest first."""
    lines = []
    for suffix in ('.2', '.1', ''):
        path = Path(f'{session_log.LOG_PATH}{suffix}')
        if not path.is_file() or path.stat().st_mtime * 1000 < start:
            continue
        with open(path, encoding='utf-8', errors='replace') as file:
            for line in file:
                found = STAMP.match(line)
                if not found or found[3].startswith(NOISE):
                    continue
                at = round(datetime.strptime(found[1], '%Y-%m-%d %H:%M:%S').timestamp() * 1000) + int(found[2])
                if start <= at <= end:
                    lines.append({'at': at, 'text': found[3]})
    return lines

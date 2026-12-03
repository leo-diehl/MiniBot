"""Incident reports and the game watch: enough left behind to see what went wrong."""

from unittest.mock import patch

import pytest

from src import incidents


def window(title, pid=1, width=1728, height=1084, owner='Tibia', layer=0):
    return {'kCGWindowOwnerName': owner, 'kCGWindowLayer': layer, 'kCGWindowName': title,
            'kCGWindowOwnerPID': pid, 'kCGWindowBounds': {'Width': width, 'Height': height}}


def test_game_state_reads_the_biggest_tibia_window():
    state = incidents.game_state([window('', width=1728, height=33), window('Tibia - Dex Lumos', pid=7),
                                  window('Other', owner='Ghostty', width=3000, height=3000)])
    assert state == {'pid': 7, 'title': 'Tibia - Dex Lumos', 'in_game': True}
    assert incidents.game_state([window('Tibia')])['in_game'] is False
    assert incidents.game_state([]) is None


@pytest.fixture
def quiet_log():
    with patch.object(incidents, 'write_session_log') as log:
        yield log


def test_game_watch_reports_logout_crash_and_restart(quiet_log):
    in_game = {'pid': 1, 'title': 'Tibia - Dex', 'in_game': True}
    watch = incidents.GameWatch()
    assert watch.update(in_game) is None
    assert watch.update(dict(in_game)) is None
    assert 'left the game' in watch.update({'pid': 1, 'title': 'Tibia', 'in_game': False})
    assert watch.update({'pid': 1, 'title': 'Tibia', 'in_game': False}) is None     # once per change
    assert watch.update(in_game) is None                                              # logged back in
    assert 'disappeared' in watch.update(None)
    assert 'restarted' in watch.update({'pid': 2, 'title': 'Tibia', 'in_game': False})


def test_game_watch_starting_outside_the_game_is_not_an_incident(quiet_log):
    watch = incidents.GameWatch()
    assert watch.update({'pid': 1, 'title': 'Tibia', 'in_game': False}) is None
    assert watch.update({'pid': 1, 'title': 'Tibia - Dex', 'in_game': True}) is None


def test_report_writes_screenshot_and_details_once_per_kind(tmp_path, monkeypatch, quiet_log):
    monkeypatch.setattr(incidents, 'INCIDENT_DIR', tmp_path)
    monkeypatch.setattr(incidents, '_last', {})
    log = tmp_path / 'session.log'
    log.write_text('line one\nline two\n')
    monkeypatch.setattr(incidents, 'LOG_PATH', log)
    clock = [1000.0]

    def capture(path):
        path.write_bytes(b'png')
        return str(path)

    base = incidents.report('Spells paused', {'mana': 500}, kind='spells', background=False,
                            clock=lambda: clock[0], capture=capture)
    text = base.with_suffix('.txt').read_text()
    assert 'Spells paused' in text and '"mana": 500' in text and 'line two' in text
    assert base.with_suffix('.png').exists()
    clock[0] += 60
    assert incidents.report('Spells paused', kind='spells', background=False,
                            clock=lambda: clock[0], capture=capture) is None   # repeat within 5 min
    clock[0] += incidents.REPEAT_SECONDS
    assert incidents.report('Spells paused', kind='spells', background=False,
                            clock=lambda: clock[0], capture=capture) is not None


def test_old_reports_are_pruned(tmp_path, monkeypatch):
    monkeypatch.setattr(incidents, 'INCIDENT_DIR', tmp_path)
    for i in range(5):
        (tmp_path / f'2026_{i}.txt').write_text('x')
        (tmp_path / f'2026_{i}.png').write_bytes(b'x')
    incidents._prune(keep=2)
    assert sorted(p.name for p in tmp_path.iterdir()) == ['2026_3.png', '2026_3.txt', '2026_4.png', '2026_4.txt']

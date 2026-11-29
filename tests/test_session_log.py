"""Persistent diagnostics must remain bounded and never break bot input."""

import logging

import pytest

from src import session_log


@pytest.fixture
def diagnostics(tmp_path, monkeypatch):
    monkeypatch.setattr(session_log, 'LOG_PATH', tmp_path / 'debug' / 'session.log')
    monkeypatch.setattr(session_log, '_logger', None)
    yield session_log
    logger = logging.getLogger('minibot.session')
    for handler in logger.handlers[:]:
        handler.close()
        logger.removeHandler(handler)


def test_actions_and_focus_information_are_written_with_bounded_rotation(diagnostics):
    diagnostics.write_session_log('Runes: pressed f11')
    diagnostics.write_session_log('Game focus: app=com.tibia.client; game_input=True')
    content = diagnostics.LOG_PATH.read_text()
    assert 'Runes: pressed f11' in content
    assert 'app=com.tibia.client' in content
    handler = diagnostics._logger.handlers[0]
    assert handler.maxBytes == 1_000_000
    assert handler.backupCount == 2


def test_unwritable_diagnostics_do_not_stop_the_bot(diagnostics):
    diagnostics.LOG_PATH.parent.write_text('blocks directory creation')
    diagnostics.write_session_log('still safe to run')
    assert diagnostics._logger is None

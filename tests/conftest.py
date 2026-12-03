"""Tests never write to the real debug/session.log (it is the evidence after an incident)."""

import pytest

from src import session_log


@pytest.fixture(autouse=True, scope='session')
def _private_session_log(tmp_path_factory):
    original, session_log.LOG_PATH = session_log.LOG_PATH, tmp_path_factory.mktemp('log') / 'session.log'
    session_log._logger = None
    yield
    session_log.LOG_PATH, session_log._logger = original, None

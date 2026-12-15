"""Tests never write to the real debug/session.log (it is the evidence after an incident), and never reach your phone."""

import pytest

from src import client_restart, notify, session_log


@pytest.fixture(autouse=True, scope='session')
def _private_session_log(tmp_path_factory):
    original, session_log.LOG_PATH = session_log.LOG_PATH, tmp_path_factory.mktemp('log') / 'session.log'
    session_log._logger = None
    yield
    session_log.LOG_PATH, session_log._logger = original, None


@pytest.fixture(autouse=True)
def _no_tibia(monkeypatch):
    """Restarting Tibia quits and opens real apps: on 2026-12-15 a test opened the launcher next to a game."""
    def never(*args, **kwargs):
        raise AssertionError('a test must not quit or open Tibia')
    monkeypatch.setattr(client_restart, '_app', never)
    monkeypatch.setattr(client_restart.Client, 'open_launcher', never)
    monkeypatch.setattr(client_restart.Client, 'to_front', never)


@pytest.fixture(autouse=True)
def _no_phone(monkeypatch):
    def never(*args):
        raise AssertionError('a test must not use the network or the Keychain')
    monkeypatch.setattr(notify, '_ask', never)
    monkeypatch.setattr(notify, '_saved', never)
    monkeypatch.setattr(notify, '_keys', None)
    monkeypatch.setattr(notify, '_keys_at', float('-inf'))

"""Bounded local diagnostics that survive closing the app."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import threading

LOG_PATH = Path(__file__).resolve().parent.parent / 'debug' / 'session.log'
_logger = None
_lock = threading.Lock()


def write_session_log(message):
    global _logger
    try:
        with _lock:
            if _logger is None:
                LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
                handler = RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=2, encoding='utf-8')
                handler.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
                _logger = logging.getLogger('minibot.session')
                _logger.handlers.clear()
                _logger.addHandler(handler)
                _logger.setLevel(logging.INFO)
                _logger.propagate = False
            _logger.info('%s', message)
    except OSError:
        # Diagnostics must never stop gameplay or prevent the UI log updating.
        return

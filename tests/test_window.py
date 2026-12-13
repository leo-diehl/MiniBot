"""The small window, with a stand-in for Tk: opening a real one would take the focus from the game."""

import importlib
import sys
import tkinter
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tests.fake_bot import SAVED, FakeGame, install
from src.managers import config_manager as config


class Widget:
    """Keeps its options, as a Tk widget does."""

    def __init__(self, *args, **options):
        self.options = options

    def configure(self, **options):
        self.options.update(options)

    def cget(self, name):
        return self.options.get(name, '')

    def grid(self, **place):
        pass


class Tk(Widget):
    def __init__(self):
        super().__init__()
        self.later, self.destroyed, self.on_close = [], False, {}

    def after(self, ms, function):
        self.later.append((ms, function))
        return len(self.later)

    def protocol(self, name, function):
        self.on_close[name] = function

    createcommand = protocol
    after_cancel = title = resizable = bind = lambda self, *args: None

    def destroy(self):
        self.destroyed = True


@pytest.fixture
def window(tmp_path, monkeypatch):
    for name in ('Label', 'Button', 'Frame'):
        monkeypatch.setattr(ttk, name, Widget)
    monkeypatch.setattr(tkinter, 'Tk', Tk)
    monkeypatch.delitem(sys.modules, 'src.window', raising=False)
    install(FakeGame(), tmp_path, monkeypatch.setattr)
    config.save_config(SAVED)
    module = importlib.import_module('src.window')
    module.webbrowser = SimpleNamespace(open=Mock())
    window = module.Window(port=0)
    window.browser = module.webbrowser.open
    yield window
    window.close()
    sys.modules.pop('src.window', None)


def test_it_says_whether_the_bot_runs(window):
    assert window.status.cget('text') == 'Not running' and window.stop_button.cget('state') == 'disabled'
    window.app.start_bot()
    window._show_status()
    assert window.status.cget('text') == 'Starting in 5' and window.stop_button.cget('state') == 'normal'
    window.stop_button.options['command']()
    window._show_status()
    assert window.status.cget('text') == 'Not running'


def test_the_browser_opens_unless_a_page_is_still_there(window):
    window.web.state()
    window._open_if_nobody_looks()
    window.browser.assert_not_called()
    window.web.asked_at = None
    window._open_if_nobody_looks()
    window.browser.assert_called_once_with(window.web.url)


def test_the_app_goes_on_after_a_failure(window):
    window.app.post(Mock(side_effect=RuntimeError('boom')))
    before = len(window.later)
    with pytest.raises(RuntimeError):
        window._pump()
    assert len(window.later) == before + 1


def test_closing_it_ends_everything(window):
    window.on_close['WM_DELETE_WINDOW']()
    assert window.destroyed and window.app._closing

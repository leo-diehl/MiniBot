"""The page gets the bot's state and its buttons work; nobody else's page gets anywhere."""

import http.client
import json
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.web_bridge import SWITCHES, WebBridge
from src.web_server import Refused, WebServer


@pytest.fixture
def web(tmp_path):
    page = tmp_path / 'dist'
    (page / 'assets').mkdir(parents=True)
    (page / 'index.html').write_text('<html lang="en">page</html>')
    (page / 'assets' / 'app.js').write_text('run()')
    (tmp_path / 'setup.json').write_text('secret')
    s = SimpleNamespace(start=Mock(return_value={'ok': 1}), call=lambda function, *args: function(*args))
    s.server = WebServer(lambda function, *args: s.call(function, *args), lambda: {'session': 1}, {'start': s.start}, port=0, page=page)
    s.server.start(poll=0.01)

    def ask(method, path, body=None, **headers):
        connection = http.client.HTTPConnection('127.0.0.1', s.server.port, timeout=5)
        connection.request(method, path, body=body, headers={name.replace('_', '-'): value for name, value in headers.items()})
        answer = connection.getresponse()
        return answer.status, answer.read().decode(), answer.getheader('Content-Type')
    s.ask = ask
    yield s
    s.server.close()


def test_the_page_knows_that_a_bot_serves_it(web):
    assert web.ask('GET', '/') == (200, '<html data-bot lang="en">page</html>', 'text/html; charset=utf-8')
    assert web.ask('GET', '/assets/app.js')[1:] == ('run()', 'text/javascript')
    assert json.loads(web.ask('GET', '/api/state')[1]) == {'session': 1}


@pytest.mark.parametrize('path', ['/../setup.json', '/%2e%2e/setup.json', '/assets/../../setup.json', '//etc/hosts', '/nothing'])
def test_only_files_of_the_page_are_served(web, path):
    status, text, _ = web.ask('GET', path)
    assert status == 404 and 'secret' not in text


def test_a_page_that_is_not_built_says_how(web):
    (web.server.page / 'index.html').unlink()
    assert 'npm run build' in web.ask('GET', '/')[1]


def test_commands_need_the_header(web):
    assert web.ask('POST', '/api/start', X_MiniBot='1')[0] == 200
    web.start.assert_called_once_with({})
    assert web.ask('POST', '/api/start')[0] == 403
    assert web.ask('GET', '/api/start')[0] == 404
    web.start.assert_called_once()


@pytest.mark.parametrize('headers', [{'Origin': 'https://example.com'}, {'Origin': 'null'}, {'Host': 'example.com:8757'}])
def test_other_websites_are_refused(web, headers):
    assert web.ask('POST', '/api/start', X_MiniBot='1', **headers)[0] == 403
    web.start.assert_not_called()


def test_a_strange_host_cannot_even_read(web):
    """A website can point its own name at 127.0.0.1."""
    assert web.ask('GET', '/api/state', Host='example.com')[0] == 403


def test_its_own_page_is_accepted(web):
    assert web.ask('POST', '/api/start', X_MiniBot='1', Origin=f'http://localhost:{web.server.port}')[0] == 200


@pytest.mark.parametrize('error, status', [(Refused('no Tibia'), 409), (TimeoutError(), 503), (ValueError('broken'), 500)])
def test_failures_are_told(web, error, status):
    web.start.side_effect = error
    assert web.ask('POST', '/api/start', X_MiniBot='1')[0] == status


@pytest.mark.parametrize('body', ['[]', 'x', '1'])
def test_a_bad_body_is_refused(web, body):
    assert web.ask('POST', '/api/start', body=body, X_MiniBot='1')[0] == 400


# --- the bridge to the window

@pytest.fixture
def app():
    from copy import deepcopy
    from src.managers.settings_manager import DEFAULTS
    ui = SimpleNamespace(_runner=None, _start_job=None, _countdown_left=0, _start_refused=None, bot_running=False,
                         _live_status={}, runtime_settings=deepcopy(DEFAULTS), start_issues=Mock(return_value=['Food: add one']),
                         feature_status=lambda feature: (feature, True), start_bot=Mock(), stop_bot=Mock(), retry_spells=Mock(),
                         flush_settings=Mock(return_value=True),
                         variables={f'{feature}_enabled': Mock() for feature in SWITCHES.values()})
    ui.bridge = WebBridge(ui, to_front=Mock())
    return ui


def test_before_start_it_shows_what_is_missing(app):
    state = json.loads(json.dumps(app.bridge.state()))
    assert state['session']['mode'] == 'idle' and state['issues'] == ['Food: add one']
    assert state['activities']['cast'] == {'text': 'rune', 'fine': True} and state['on']['cast'] is False
    assert state['flow']['initial'] == 'runemaking'


def test_start_goes_through_the_window_and_tells_why_not(app):
    app._start_refused = 'Enable at least one feature'
    with pytest.raises(Refused, match='Enable'):
        app.bridge.start_bot({})

    def start():
        app._start_job, app._countdown_left = 'job', 5
    app.start_bot.side_effect = start
    session = app.bridge.start_bot({})['session']
    assert (session['mode'], session['count']) == ('countdown', 5)


def test_done_puts_an_ended_session_away(app):
    from tests.test_bot_runner import session as make
    s = next(make.__wrapped__() if hasattr(make, '__wrapped__') else make._get_wrapped_function()())
    app._runner = s.runner
    s.runner.record.end('You stopped it', '')
    assert app.bridge.state()['session']['mode'] == 'ended'
    assert app.bridge.done({})['session']['mode'] == 'idle'


def test_a_switch_is_saved_like_one_in_the_window(app):
    app.bridge.switch({'name': 'cast', 'on': True})
    app.variables['rune_enabled'].set.assert_called_once_with(True)
    app.flush_settings.assert_called_once()
    for body in ({'name': 'timer', 'on': True}, {'name': 'cast', 'on': 'yes'}, {}):
        with pytest.raises(Refused):
            app.bridge.switch(body)


def test_requests_run_on_the_windows_thread(app):
    waiting = []
    app._post = waiting.append
    results = []
    asker = threading.Thread(target=lambda: results.append(app.bridge.on_tk(lambda: threading.current_thread().name)))
    asker.start()
    while not waiting:
        pass
    waiting.pop()()
    asker.join()
    assert results == [threading.current_thread().name]


def test_a_command_the_page_gave_up_on_is_not_done_later(app, monkeypatch):
    monkeypatch.setattr('src.web_bridge.ANSWER_SECONDS', 0.01)
    late, done = [], Mock()
    app._post = late.append
    with pytest.raises(TimeoutError):
        app.bridge.on_tk(done)
    late.pop()()
    done.assert_not_called()

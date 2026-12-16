"""The page gets the bot's state and its buttons work; nobody else's page gets anywhere."""

import http.client
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.web_server import NotFound, Refused, WebServer


@pytest.fixture
def web(tmp_path):
    page = tmp_path / 'dist'
    (page / 'assets').mkdir(parents=True)
    (page / 'index.html').write_text('<html lang="en">page</html>')
    (page / 'assets' / 'app.js').write_text('run()')
    (tmp_path / 'setup.json').write_text('secret')
    s = SimpleNamespace(start=Mock(return_value={'ok': 1}), picture=Mock(return_value=(b'png', 'image/png')))
    s.server = WebServer({'state': lambda rest: {'session': 1}, 'picture': s.picture}, {'start': s.start}, port=0, page=page)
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


def test_pictures_are_sent_as_they_are_and_not_to_other_sites(web):
    assert web.ask('GET', '/api/picture/ring') == (200, 'png', 'image/png')
    web.picture.assert_called_once_with('ring')
    web.picture.side_effect = NotFound
    assert web.ask('GET', '/api/picture/x')[0] == 404


MAC = 'my-mac.tail1234.ts.net'


def test_a_picture_that_did_not_change_is_not_sent_again(web):
    def look(**headers):
        connection = http.client.HTTPConnection('127.0.0.1', web.server.port, timeout=5)
        connection.request('GET', '/api/picture', headers=headers)
        answer = connection.getresponse()
        return answer.status, answer.read(), answer.getheader('ETag')
    status, data, tag = look()
    assert (status, data) == (200, b'png') and tag
    assert look(**{'If-None-Match': tag}) == (304, b'', tag)
    web.picture.return_value = b'new', 'image/png'
    assert look(**{'If-None-Match': tag})[:2] == (200, b'new')


def test_your_other_devices_reach_it_through_tailscale(web):
    assert web.ask('GET', '/api/state', Host=MAC)[0] == 200
    assert web.ask('POST', '/api/start', X_MiniBot='1', Host=MAC, Origin=f'http://{MAC}')[0] == 200


@pytest.mark.parametrize('headers', [
    {'Host': MAC, 'Tailscale-Funnel-Request': '?1'}, {'Host': MAC + '.example.com'}, {'Host': 'ts.net'},
    {'Host': MAC, 'Origin': 'https://other.tail9999.ts.net'}, {'Host': MAC, 'Origin': 'https://example.com'}])
def test_but_not_the_public_internet_or_another_site(web, headers):
    assert web.ask('POST', '/api/start', X_MiniBot='1', **headers)[0] == 403

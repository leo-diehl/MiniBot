"""The web interface's door into the bot: the page, its state, and a few commands.

It answers this Mac only (127.0.0.1). Any website open in the browser can also
send requests there, so every request must name this server as its host, and a
command must carry a header that a page from elsewhere cannot add.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import traceback
from urllib.parse import urlsplit

from src.session_log import write_session_log

PORT = 8757
HEADER = 'X-MiniBot'
PAGE = Path(__file__).resolve().parent.parent / 'web' / 'dist'
MAX_BODY = 10_000
TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml',
         '.woff2': 'font/woff2', '.png': 'image/png', '.ico': 'image/x-icon', '.json': 'application/json'}
NOT_BUILT = ('<!doctype html><meta charset="utf-8"><title>MiniBot</title><p>The page is not built yet. In the MiniBot '
             'folder, run <code>cd web && PATH="$PWD/../.tools/node/bin:$PATH" npm run build</code>, then reload.')


class Refused(Exception):
    """A command that cannot be done now; its text is for the user."""


class WebServer:
    """`call(function, *args)` runs a function where the bot's state lives and returns its result.

    `state()` gives what the page shows; `commands` is {name: function(body)}.
    """

    def __init__(self, call, state, commands, port=PORT, page=PAGE):
        self.call, self.state, self.commands, self.page = call, state, commands, Path(page)
        self._http = ThreadingHTTPServer(('127.0.0.1', port), self._handler())
        self._http.daemon_threads = True
        self.port = self._http.server_address[1]
        self.url = f'http://localhost:{self.port}/'
        self.hosts = {f'localhost:{self.port}', f'127.0.0.1:{self.port}'}

    def start(self, poll=0.5):
        threading.Thread(target=self._http.serve_forever, args=(poll,), name='web', daemon=True).start()

    def close(self):
        self._http.shutdown()
        self._http.server_close()

    def file(self, path):
        """(bytes, type) of a file of the page, or None. Nothing outside its folder."""
        wanted = (self.page / path.lstrip('/')).resolve()
        if path == '/':
            wanted = self.page.resolve() / 'index.html'
            if not wanted.is_file():
                return NOT_BUILT.encode(), TYPES['.html']
            # The same page is the prototype when it is served without a bot.
            return wanted.read_bytes().replace(b'<html', b'<html data-bot', 1), TYPES['.html']
        if not wanted.is_relative_to(self.page.resolve()) or not wanted.is_file():
            return None
        return wanted.read_bytes(), TYPES.get(wanted.suffix, 'application/octet-stream')

    def _handler(server):
        class Handler(BaseHTTPRequestHandler):
            server_version, sys_version = 'MiniBot', ''
            timeout = 20

            def log_message(self, *args):
                pass                    # one request a second would flood the terminal

            def _send(self, status, body, kind='application/json'):
                if not isinstance(body, bytes):
                    body = json.dumps(body).encode()
                self.send_response(status)
                self.send_header('Content-Type', kind)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-cache')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Content-Security-Policy', "frame-ancestors 'none'")
                self.end_headers()
                self.wfile.write(body)

            def _answer(self, function, *args):
                try:
                    self._send(200, server.call(function, *args))
                except Refused as exc:
                    self._send(409, {'error': str(exc)})
                except TimeoutError:
                    self._send(503, {'error': 'MiniBot is not answering'})
                except Exception as exc:
                    write_session_log('Web request failed:\n' + traceback.format_exc())
                    self._send(500, {'error': f'MiniBot could not do that: {exc}'})

            def _known_host(self):
                if self.headers.get('Host') in server.hosts:
                    return True
                self._send(403, {'error': 'unknown host'})
                return False

            def do_GET(self):
                if not self._known_host():
                    return
                path = urlsplit(self.path).path
                if path == '/api/state':
                    return self._answer(server.state)
                found = server.file(path)
                if found is None:
                    return self._send(404, {'error': 'not found'})
                self._send(200, *found)

            def do_POST(self):
                if not self._known_host():
                    return
                origin = self.headers.get('Origin')
                if self.headers.get(HEADER) != '1' or (origin and urlsplit(origin).netloc not in server.hosts):
                    return self._send(403, {'error': 'only the MiniBot page can do this'})
                command = server.commands.get(urlsplit(self.path).path.removeprefix('/api/'))
                if command is None:
                    return self._send(404, {'error': 'not found'})
                try:
                    size = int(self.headers.get('Content-Length') or 0)
                    if not 0 <= size <= MAX_BODY:
                        raise ValueError
                    body = json.loads(self.rfile.read(size) or b'{}')
                    if not isinstance(body, dict):
                        raise ValueError
                except ValueError:
                    return self._send(400, {'error': 'bad request'})
                self._answer(command, body)

        return Handler

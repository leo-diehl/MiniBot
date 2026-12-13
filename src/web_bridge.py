"""What the web interface may see and do, on top of the window that runs the bot.

Everything here runs on Tk's thread, like a click in the window, so the two
interfaces cannot get in each other's way. Start and Stop are the window's own.
"""

import queue
import sys
import time

from src.routine import carry_over
from src.session_record import live_session
from src.web_server import PORT, Refused, WebServer

# Switches in the web interface (web/src/state/store.ts) and the features they are.
SWITCHES = {'cast': 'rune', 'restock': 'restock', 'boots': 'boots', 'food': 'food', 'ring': 'ring', 'dance': 'dance',
            'chat': 'chat', 'relog': 'relog'}
ANSWER_SECONDS = 3
CHECK_SECONDS = 3           # looking for what blocks Start means looking for the game window


def bring_game_to_front():
    from src.incidents import game_state
    state = game_state()
    if state is None:
        raise Refused('Tibia is not open')
    import AppKit
    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(state['pid'])
    if app is None or not app.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps):
        raise Refused('macOS did not bring Tibia to the front')


class WebBridge:
    def __init__(self, app, to_front=bring_game_to_front):
        self.app, self.to_front = app, to_front
        self.server, self.problem = None, None
        self._dismissed = None      # the ended session the user is done with
        self._issues, self._issues_at = [], None

    @property
    def url(self):
        return self.server.url if self.server else None

    def start(self, port=PORT):
        try:
            self.server = WebServer(self.on_tk, self.state, {
                'start': self.start_bot, 'stop': self.stop_bot, 'done': self.done, 'retry': self.retry,
                'front': self.front, 'switch': self.switch}, port)
        except OSError as exc:
            self.problem = f'The new interface is not available: {exc}'
            self.app.log(self.problem)
            return
        self.server.start()

    def close(self):
        if self.server:
            self.server.close()

    def on_tk(self, function, *args):
        """Run it on Tk's thread and return its result. TimeoutError if the window is too busy."""
        answers, given_up = queue.Queue(), []

        def run():
            if given_up:
                return              # a Start that comes too late is worse than none
            try:
                answers.put((function(*args), None))
            except Exception as exc:
                answers.put((None, exc))

        self.app._post(run)
        try:
            result, error = answers.get(timeout=ANSWER_SECONDS)
        except queue.Empty:
            given_up.append(True)
            raise TimeoutError from None
        if error:
            raise error
        return result

    # --- what it shows

    def _session(self, routine):
        app = self.app
        runner = app._runner
        if app._start_job is not None:
            return {'mode': 'countdown', 'count': app._countdown_left, 'now': round(time.time() * 1000)}
        if runner is None or runner is self._dismissed:
            return {'mode': 'idle', 'count': 0, 'now': round(time.time() * 1000)}
        return live_session(runner, routine, app._live_status.get('game_waiting'))

    def _start_issues(self):
        now = time.monotonic()
        if self._issues_at is None or now - self._issues_at >= CHECK_SECONDS:
            self._issues, self._issues_at = self.app.start_issues(), now
        return self._issues

    def state(self):
        app, values = self.app, self.app.runtime_settings
        routine = carry_over(values)
        session = self._session(routine)
        activities = {}
        for name, feature in SWITCHES.items():
            text, fine = app.feature_status(feature)
            activities[name] = {'text': text, 'fine': fine}
        return {
            'session': session, 'flow': routine['flow'], 'spells': routine['spells'],
            'on': {name: bool(values[f'{feature}_enabled']) for name, feature in SWITCHES.items()},
            'activities': activities,
            'issues': self._start_issues() if session['mode'] in ('idle', 'ended') else [],
        }

    # --- what it can do

    def start_bot(self, body):
        app = self.app
        app.start_bot()
        if app._start_job is None:
            self._issues_at = None
            raise Refused(app._start_refused or 'A session is already running')
        self._dismissed = app._runner       # the session before this one
        return self.state()

    def stop_bot(self, body):
        self.app.stop_bot()
        return self.state()

    def done(self, body):
        if not self.app.bot_running:
            self._dismissed = self.app._runner
        return self.state()

    def retry(self, body):
        if not self.app.bot_running:
            raise Refused('The bot is not running')
        self.app.retry_spells()
        return self.state()

    def front(self, body):
        if sys.platform != 'darwin':
            raise Refused('This needs macOS')
        self.to_front()
        return self.state()

    def switch(self, body):
        feature = SWITCHES.get(body.get('name'))
        if feature is None or not isinstance(body.get('on'), bool):
            raise Refused('Unknown switch')
        self.app.variables[f'{feature}_enabled'].set(body['on'])
        self._issues_at = None
        if not self.app.flush_settings():
            raise Refused('The settings could not be saved')
        return self.state()

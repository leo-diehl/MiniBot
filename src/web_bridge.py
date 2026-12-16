"""What the web interface may see and do.

A request comes in on a thread of the web server. Whatever touches the App runs
on the App's own thread (on_app); only slow, harmless work (taking a picture of
the game, reading old reports) stays on the request's thread.
"""

import io
import queue
import sys
import time

from src import dry_run, history, incidents, notify, screen_setup
from src.activities import SWITCHES
from src.activity_messages import usable_messages
from src.blocks.answering import Unsendable
from src.flow import FlowError
from src.remote_control import RemoteControl
from src.routine import active_flow, check_flow, check_own, check_spells
from src.screen_setup import SetupError
from src.session_record import live_session
from src.web_server import PORT, NotFound, Refused, WebServer

# Switches in the web interface (web/src/state/store.ts) and the features they are.
# Numbers on the Activities page and the settings they are.
EVERY = {'food': 'food', 'dance': 'dance', 'chat': 'chat'}
FIELDS = {'skipEmpty': 'food_read_counts', 'ringOn': 'ring_key', 'ringOff': 'ring_unequip_key', 'ringStall': 'ring_stall_minutes',
          'spareFirst': 'boots_swap_enabled', 'ignoreNames': 'listen_ignore'}
ANSWER_SECONDS = 3
CHECK_SECONDS = 3           # looking for what blocks Start means looking for the game window


def bring_game_to_front():
    if sys.platform != 'darwin':
        raise Refused('This needs macOS')
    done = incidents.bring_game_to_front()
    if not done:
        raise Refused('Tibia is not open' if done is None else 'macOS did not bring Tibia to the front')


def png(image):
    file = io.BytesIO()
    image.save(file, 'PNG')
    return file.getvalue(), 'image/png'


class WebBridge:
    def __init__(self, app, to_front=bring_game_to_front):
        self.app, self.to_front = app, to_front
        self.remote = RemoteControl(app, self.on_app, to_front)
        self.server, self.problem = None, None
        self.asked_at = None        # when a page last wanted to know something
        self._dismissed = None      # the ended session the user is done with
        self._issues, self._issues_at = [], None

    @property
    def url(self):
        return self.server.url if self.server else None

    def reads(self):
        return {'state': lambda rest: self.on_app(self.state), 'history': self.history, 'log': self.log,
                'picture': self.picture, 'view': self.view, 'reference': self.reference, 'incident': self.incident}

    def commands(self):
        on_app = {'start': self.start_bot, 'stop': self.stop_bot, 'done': self.done, 'retry': self.retry, 'no_answer': self.no_answer,
                  'answer': self.answer, 'go_on': self.go_on, 'log_out': self.log_out, 'log_in': self.log_in, 'restart_tibia': self.restart_tibia, 'front': self.front,
                  'switch': self.switch, 'save': self.save, 'area': self.area, 'keep': self.keep, 'teach': self.teach,
                  'role': self.role, 'test': self.test, 'test_cancel': self.test_cancel}
        return {**{name: self._command(function) for name, function in on_app.items()},
                'notify_test': self.notify_test, 'picture': self.take_picture, 'dry_run': self.dry_run, 'control': self.control}

    def start(self, port=PORT):
        try:
            self.server = WebServer(self.reads(), self.commands(), port)
        except OSError as exc:
            self.problem = f'The interface is not available: {exc}'
            self.app.log(self.problem)
            return
        self.server.start()

    def close(self):
        if self.server:
            self.server.close()

    def _command(self, function):
        """On the App's thread; then the page gets the state as it is now."""
        def run(body):
            try:
                function(body)
            except SetupError as exc:
                raise Refused(str(exc)) from None
            except (KeyError, TypeError, AttributeError) as exc:
                raise Refused(f'MiniBot did not understand that ({exc!r})') from None
            return self.state()
        return lambda body: self.on_app(run, body)

    def on_app(self, function, *args):
        """Run it on the App's thread and return its result. TimeoutError if that is too busy."""
        answers, given_up = queue.Queue(), []

        def run():
            if given_up:
                return              # a Start that comes too late is worse than none
            try:
                answers.put((function(*args), None))
            except Exception as exc:
                answers.put((None, exc))

        self.app.post(run)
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
        app, runner = self.app, self.app.runner
        if app.starting:
            return {'mode': 'countdown', 'count': app.countdown_left, 'now': round(time.time() * 1000)}
        if runner is None or runner is self._dismissed:
            return {'mode': 'idle', 'count': 0, 'now': round(time.time() * 1000)}
        return live_session(runner, routine, app.live_status.get('game_waiting'))

    def _start_issues(self):
        now = time.monotonic()
        if self._issues_at is None or now - self._issues_at >= CHECK_SECONDS:
            self._issues, self._issues_at = self.app.start_issues(), now
        return self._issues

    def _setup(self):
        values = self.app.runtime_settings
        return {
            'foods': [{'id': food['id'], 'hotkey': food['key'], 'name': food['name']} for food in values['foods']],
            'every': {name: {'from': values[f'{key}_interval'], 'to': values[f'{key}_interval_max']} for name, key in EVERY.items()},
            'messages': values['chat_text'], **{name: values[key] for name, key in FIELDS.items()}}

    def state(self):
        self.asked_at = time.monotonic()
        app = self.app
        # First: it may load the areas of another window size.
        issues = [] if app.active else self._start_issues()
        values = app.runtime_settings
        routine = values['routine']
        activities = {}
        for name, feature in SWITCHES.items():
            text, fine = app.feature_status(feature)
            activities[name] = {'text': text, 'fine': fine}
        for item in routine['own']:
            text, fine = app.feature_status(f"own:{item['id']}")
            activities[f"own:{item['id']}"] = {'text': text, 'fine': fine}
        return {
            'session': self._session(routine), 'flow': routine['flow'], 'draft': values['routine_draft'], 'spells': routine['spells'],
            'own': routine['own'],
            'setup': self._setup(), 'refused': usable_messages(values['chat_text'])[1],
            'on': {name: bool(values[f'{feature}_enabled']) for name, feature in SWITCHES.items()},
            'activities': activities, 'issues': issues, 'otherSizes': [] if app.active else app.complete_sizes(),
            'screen': app.screen.state(), 'history': history.version(),
            'notifyReady': not any(item['kind'] == 'notify' for item in routine['own']) or notify.keys() is not None,
        }

    def history(self, rest):
        runner = self.app.runner
        running = runner.record.started_at if runner and not runner.record.ended else None
        return {'sessions': history.sessions(running), 'incidents': history.incident_list()}

    def log(self, rest):
        start, _, end = rest.partition('-')
        if not start.isdigit() or not end.isdigit():
            raise NotFound
        return {'lines': history.log_between(int(start), int(end))}

    def incident(self, rest):
        picture = history.incident_picture(rest)
        if picture is None:
            raise NotFound
        return picture, 'image/png'

    def picture(self, rest):
        picture = self.app.screen.picture
        if picture is None:
            raise NotFound
        return picture.png(), 'image/png'

    def view(self, rest):
        """The game now, small enough for a phone on mobile data. "sharp" has every pixel of the screen."""
        try:
            image, scale = screen_setup.capture_with_menus()[:2]
        except SetupError as exc:
            raise Refused(str(exc)) from None
        file = io.BytesIO()
        (image if rest == 'sharp' or scale < 2 else image.reduce(scale)).convert('RGB').save(file, 'JPEG', quality=65)
        return file.getvalue(), 'image/jpeg'

    def reference(self, rest):
        kept = self.app.screen.reference(rest) if rest in ('ring', 'boots') or rest in self.app.screen.slots() else None
        if kept is None:
            raise NotFound
        return png(kept)

    # --- what it can do

    def start_bot(self, body):
        before = self.app.runner
        self.app.start_bot()
        self._issues_at = None
        if self.app.start_refused:
            raise Refused(self.app.start_refused)
        self._dismissed = before            # it makes place for the new one

    def stop_bot(self, body):
        self.app.stop_bot()

    def done(self, body):
        if not self.app.bot_running:
            self._dismissed = self.app.runner

    def retry(self, body):
        if not self.app.bot_running:
            raise Refused('The bot is not running')
        self.app.retry()

    def no_answer(self, body):
        if self.app.bot_running:
            self.app.runner.listening.no_answer_needed()

    def _runner(self):
        runner = self.app.runner
        if not self.app.bot_running or runner.record.ended:
            raise Refused('The bot is not running')
        return runner

    def answer(self, body):
        """Write it in the game: {'text', 'to': a name or None, 'erase'}."""
        runner = self._runner()
        if runner.relogger and not runner.relogger.in_game:
            raise Refused('Your character is logged out')
        if not isinstance(body['text'], str):
            raise Refused('Write something first')
        try:
            runner.answering.begin(body['text'], body.get('to'), bool(body.get('erase')))
        except Unsendable as exc:
            raise Refused(str(exc)) from None

    def go_on(self, body):
        runner = self._runner()
        runner.ask(runner.go_on)

    def log_in(self, body):
        runner = self._relogging()
        runner.ask(runner.log_in_now)

    def restart_tibia(self, body):
        runner = self._relogging(restart=True)
        runner.ask(runner.restart_tibia)

    def _relogging(self, restart=False):
        runner = self._runner()
        if runner.relogger is None:
            raise Refused('This needs macOS')
        why = runner.relogger.why_not(restart)
        if why:
            raise Refused(why)
        return runner

    def log_out(self, body):
        runner = self._runner()
        runner.ask(runner.log_out)

    def front(self, body):
        if sys.platform != 'darwin':
            raise Refused('This needs macOS')
        self.to_front()

    def control(self, body):
        """A click, a key or text of yours. It waits for the game, so not on the App's thread."""
        try:
            return self.remote.do(body)
        except SetupError as exc:
            raise Refused(str(exc)) from None

    def switch(self, body):
        feature = SWITCHES.get(body.get('name'))
        if feature is None or not isinstance(body.get('on'), bool):
            raise Refused('Unknown switch')
        self._saving(self.app.switch, feature, body['on'])

    def _saving(self, save, *args):
        self._issues_at = None
        try:
            errors = save(*args)
        except OSError as exc:
            raise Refused(f'The settings could not be saved: {exc}') from None
        if errors:
            raise Refused('Not saved: ' + '; '.join(errors.values()))

    def save(self, body):
        """Whatever was edited: {'spells', 'own', 'flow', 'draft'} together, and 'setup'."""
        if 'flow' in body:
            self._saving(self.app.save_routine, body['spells'], body['flow'], body['draft'], body.get('own'))
        if 'setup' in body:
            self._saving(self._save_setup, body['setup'])

    def _save_setup(self, setup):
        now = {food['id']: food for food in self.app.runtime_settings['foods']}
        foods = []
        for food in setup['foods']:
            before = now.get(food['id'], {})
            foods.append({'id': str(food['id']), 'name': str(food['name']), 'key': str(food['hotkey']).strip(),
                          'region': before.get('region'), 'window': before.get('window')})
        changes = {'foods': foods, **{key: setup[name] for name, key in FIELDS.items()}}
        for name, key in EVERY.items():
            changes.update({f'{key}_interval': setup['every'][name]['from'], f'{key}_interval_max': setup['every'][name]['to']})
        messages, _ = usable_messages(setup['messages'])
        return self.app.save({**changes, 'chat_text': setup['messages'], 'chat_messages': messages})

    def take_picture(self, body):
        try:
            picture = screen_setup.take()
        except SetupError as exc:
            raise Refused(str(exc)) from None
        return self.on_app(self._command_now(lambda: self.app.use_picture(picture)))

    def notify_test(self, body):
        """Waits for Pushover, so not on the App's thread."""
        item = next((item for item in self.on_app(self.app.settings.snapshot)['routine']['own']
                     if item['id'] == body.get('id') and item['kind'] == 'notify'), None)
        if item is None:
            raise Refused('That notification is gone')
        try:
            notify.send_test(item.get('text') or item['name'], bool(item.get('urgent')))
        except notify.NotSent as exc:
            raise Refused(str(exc)) from None
        return self.on_app(self._command_now(lambda: None))

    def dry_run(self, body):
        """The routine of the page, in a made-up game. Takes seconds, so not on the App's thread."""
        values = self.on_app(self.app.settings.snapshot)
        start = body.get('start') or {}
        if set(start) - set(dry_run.START) or not all(
                isinstance(n, (int, float)) and not isinstance(n, bool) and 0 <= n <= 100_000 for n in start.values()):
            raise Refused('A dry run needs numbers to start with')
        try:
            values['routine'] = {'spells': check_spells(body['spells']), 'flow': check_flow(body['flow']), 'own': check_own(body['own'])}
            active_flow(values['routine'], {name for name in SWITCHES.values() if values[f'{name}_enabled']})
            return dry_run.ask(values, start)
        except (KeyError, FlowError) as exc:
            raise Refused(f'This flow cannot run yet: {exc}') from None
        except dry_run.DryRunFailed as exc:
            raise Refused(str(exc)) from None

    def _command_now(self, function):
        def run():
            function()
            self._issues_at = None
            return self.state()
        return run

    def area(self, body):
        self._saving(self.app.screen.set_area, body['id'], body['area'])

    def keep(self, body):
        self._saving(self.app.screen.keep, body['id'])

    def teach(self, body):
        self._saving(self.app.screen.teach, body['id'], body['text'])

    def role(self, body):
        self._saving(self.app.screen.set_role, body['id'], body['role'])

    def test(self, body):
        self.app.screen.start_test(body['what'])

    def test_cancel(self, body):
        self.app.screen.cancel_test()

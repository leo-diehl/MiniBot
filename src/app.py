"""MiniBot without its window: the settings, the session and what keeps it from starting.

Everything here runs on one thread, that of the window (src/window.py), which
calls pump() ten times a second. Other threads hand their work over with
post(). The session itself runs on its own thread (_bot_loop).
"""

import json
import queue
import sys
import threading
import time
import traceback

import pyautogui

from src import activities, client_restart, history, incidents, notify, screen_reader, window_capture
from src.activity_messages import usable_messages
from src.auto_rings import RingBot, rebind_empty_slot, switch_empty_slot_setup
from src.flow import FlowError
from src.game_context import GameObserver
from src.game_keyboard import GameKeyboard
from src.managers import config_manager as config
from src.managers.bot_runner import BotRunner, region_tuple
from src.managers.feature_manager import FeatureManager
from src.managers.settings_manager import SettingsManager
from src.restock import ROLES, load_roles
from src.routine import active_flow, own_problem, to_flow
from src.screen_setup import FOOD, SLOT, ScreenSetup, SetupError
from src.sensors import SENSORS
from src.session_log import write_session_log

COUNTDOWN = 5
WATCHDOG_SECONDS = 60
SAVE_HISTORY_SECONDS = 60


def issue(text, action=None, page=None, sub=None, feature=None):
    """Something that keeps the bot from starting, with the place in the interface to fix it."""
    return {'text': text, 'action': action, 'page': page, 'sub': sub, 'feature': feature}


def valid_key(key, combinations=False):
    parts = key.lower().split('+') if combinations else [key.lower()]
    return all(part.strip() and part.strip() in pyautogui.KEYBOARD_KEYS for part in parts)


class App:
    def __init__(self, after, after_cancel):
        self.after, self.after_cancel = after, after_cancel      # of the window: run something later
        self._calls = queue.Queue()
        self._area_note = self._migrate_areas()
        self._window_seen = self._game_signature()
        note = self._switch_screen(self._window_seen)
        self.settings = SettingsManager()
        self.runtime_settings = self.settings.snapshot()
        self.keyboard = GameKeyboard()
        self.feature_manager = FeatureManager(controls=self.keyboard)
        self.ring_bot = RingBot(controls=self.keyboard, trace=write_session_log)
        self.observer = GameObserver()
        self.runner = None
        self.bot_running = False
        self.live_status = {}
        self.countdown_left = 0
        self.start_refused = None       # why the last Start did nothing
        self._stop_event = threading.Event()
        self.input_lock = threading.Lock()      # one at a time: the bot's tick, or you from the page
        self._worker = None
        self._start_job = None
        self._closing = False
        self._last_tick = time.monotonic()
        self._next_context_poll = self._next_history_save = 0
        self._last_focus_summary = None
        self._feature_issues, self._ready = {}, set()
        self.screen = ScreenSetup(self)
        self.refresh()
        for line in filter(None, (self._area_note, note)):
            self.log(line)

    # --- one thread for everything

    def post(self, callback, *args):
        """Run it on the App's thread, from any thread."""
        self._calls.put((callback, args))

    @staticmethod
    def in_background(work):
        threading.Thread(target=work, daemon=True).start()

    def log(self, message):
        write_session_log(message)

    def pump(self):
        """What has to happen all the time: watch the game while the bot runs, and do what other threads posted."""
        if self._closing:
            return
        now = time.monotonic()
        if self.bot_running and now >= self._next_context_poll:
            summary = self.observer.poll().focus_summary()
            if summary != self._last_focus_summary:
                self._last_focus_summary = summary
                self.log(f'Game focus: {summary}')
            self._next_context_poll = now + 0.2
        if self.bot_running and now >= self._next_history_save:
            self._next_history_save = now + SAVE_HISTORY_SECONDS
            history.save(self.runner.record)
        for _ in range(100):
            try:
                callback, args = self._calls.get_nowait()
            except queue.Empty:
                break
            callback(*args)

    def game_in_front(self):
        if sys.platform != 'darwin':
            return False
        import AppKit
        app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
        return app is not None and app.bundleIdentifier() == 'com.tibia.client'

    def look_at_game(self):
        """The GameContext right now, also without a session."""
        context = self.observer.poll()
        if not self.bot_running:
            self.observer.close()
        return context

    def hands_on(self):
        """You click or type from the page: the bot stands still for a moment."""
        if self.screen.test and not self.screen.test['done']:
            raise SetupError('A test uses the mouse now. Wait until it is done.')
        if self.bot_running:
            self.runner.hands_on()

    # --- settings

    def save(self, changes):
        """Save settings; returns {name: what is wrong} for those that were refused."""
        errors = self.settings.update(changes)
        # Areas are not among the validated settings: they come from a picture, not from typing.
        areas = {key: value for key, value in changes.items() if key.endswith('_region')}
        if areas:
            config.update_values(areas)
            self.settings.values.update(areas)
        self.refresh()
        return errors

    def save_routine(self, spells=None, flow=None, draft=None, own=None):
        """While a session runs, edits to the flow wait in `draft`; otherwise they are the flow."""
        now = self.runtime_settings['routine']
        flow = now['flow'] if flow is None else flow
        if draft is not None and not self.active:
            flow, draft = draft, None
        return self.save({'routine': {'spells': now['spells'] if spells is None else spells, 'flow': flow,
                                      'own': now['own'] if own is None else own},
                          'routine_draft': draft})

    def save_messages(self, text):
        messages, _ = usable_messages(text)
        self.save({'chat_text': text, 'chat_messages': messages})

    def switch(self, feature, on):
        self.save({f'{feature}_enabled': on})

    def refresh(self):
        """Settings or reference pictures changed."""
        self.runtime_settings = self.settings.snapshot()
        self._feature_issues = {}
        for found in self._setup_issues():
            self._feature_issues.setdefault(found['feature'], found['text'])
        own = {f"own:{item['id']}" for item in self.runtime_settings['routine']['own']}
        self._ready = (set(activities.NAMES) | own) - set(self._feature_issues)
        self.screen.changed()

    def references_changed(self):
        self.refresh()
        if self.runner and self.bot_running:
            self.runner.forget_references.set()

    # --- the game window

    @staticmethod
    def _game_signature():
        try:
            return window_capture.window_signature()
        except Exception:
            return None

    @staticmethod
    def _switch_screen(signature):
        """Load the areas saved for the window Tibia has now. Returns what to say about it, or None."""
        if signature is None or not config.areas_in_window_space():
            return None
        name = config.setup_name(signature)
        previous = config.switch_area_setup(name)
        if previous is None:
            return None
        switch_empty_slot_setup(previous, name)
        return (f'Tibia has a {window_capture.describe_signature(signature)} window: loaded the areas for it. '
                f'Those for {previous} are kept.')

    @staticmethod
    def _migrate_areas():
        """Convert areas saved as screen points (older versions) to window points once."""
        data = config.load_config()
        if config.areas_in_window_space(data):
            return None
        if not any(k.endswith('_region') for k in data) and not any(f.get('region') for f in data.get('foods') or []):
            config.update_values({config.AREA_SPACE_KEY: 'window'})
            return None
        try:
            origin = window_capture.window_origin()
        except RuntimeError:
            return 'Open Tibia and restart MiniBot once, to convert the areas of an older version.'
        moved = config.migrate_areas_to_window(origin)
        if 'ring_region' in moved:
            rebind_empty_slot(*moved['ring_region'])
        return f'Converted {len(moved)} saved areas to positions in the Tibia window'

    def follow_window(self, signature, at_once=False):
        """Tibia may have moved to another screen. A size has to be seen twice: the window could be moving.

        Returns whether the areas are other ones now.
        """
        steady, self._window_seen = signature == self._window_seen, signature
        if self.active or signature is None or not (steady or at_once):
            return False
        note = self._switch_screen(signature)
        if note:
            self.settings = SettingsManager()
            self.refresh()
            self.log(note)
        return bool(note)

    def use_picture(self, picture):
        self.follow_window(picture.signature, at_once=True)
        self.screen.picture = picture
        self.screen.changed()

    # --- what is missing

    def _on(self):
        return {feature for feature in activities.NAMES if self.runtime_settings[f'{feature}_enabled']}

    def _own_in_use(self, on):
        """The user's own blocks that are on and that a phase has: {id: (item, how the phases keep it)}."""
        routine = self.runtime_settings['routine']
        try:
            flow = active_flow(routine, on)
        except FlowError:
            return {}
        found = {}
        for item in routine['own']:
            keeps = {phase.keeps(item['id']) for phase in flow.phases} - {None}
            if keeps and not item.get('off'):
                found[item['id']] = (item, keeps)
        return found

    def needed_areas(self, on=None):
        """{area id: feature that needs it} for what is switched on."""
        on, values = self._on() if on is None else on, self.runtime_settings
        needed = {}
        try:
            flow = active_flow(values['routine'], on)
        except FlowError:
            flow = None
        if flow:
            read = {sensor for phase in flow.phases for sensor in flow.sensors(phase.id)}
            rules = {c.sensor for phase in flow.phases for t in flow.exits(phase.id) for c in t.when}
            sensors = read if 'rune' in on else rules
            if 'rune' in on and flow.uses_mana:
                sensors = sensors | {'mana'}
            owner = 'rune' if 'rune' in on else 'boots'
            # What only one activity looks at is asked for with that activity, below.
            needed.update({sensor.area: owner for name, sensor in SENSORS.items()
                           if name in sensors and sensor.area and not sensor.needs})
            if any(phase.bed for phase in flow.phases):
                needed['bed'] = None            # without it the bot logs out the plain way
        needed.update({area: feature for area, feature in (('capacity', 'restock'), ('ring', 'ring'), ('boots', 'boots'))
                       if feature in on})
        if 'food' in on and values['food_read_counts']:
            needed.update({FOOD + food['id']: 'food' for food in values['foods'] if food['key']})
        for own_id, (item, _) in self._own_in_use(on).items():
            if item['kind'] == 'slot':
                needed[SLOT + own_id] = f'own:{own_id}'
            for c in item['when']:
                sensor = SENSORS[c['sensor']]
                if sensor.area and not sensor.needs:
                    needed.setdefault(sensor.area, f'own:{own_id}')
        return needed

    def complete_sizes(self):
        """The other window sizes that have every area that is missing now; nothing when none is missing."""
        missing = [area_id for area_id, feature in self.needed_areas().items() if feature and self.screen.region(area_id)[0] is None]
        found = [set(self.screen.elsewhere(area_id)) for area_id in missing]
        return sorted(name.split('@')[0] for name in set.intersection(*found)) if found else []

    def _area_issue(self, area_id, feature):
        region, window = self.screen.region(area_id)
        food = next((f for f in self.runtime_settings['foods'] if FOOD + f['id'] == area_id), None)
        name = self.screen.name(area_id)
        if region is None and self.screen.elsewhere(area_id):
            return issue(f'Check where the {name} is now.', 'Check it', 'screen', area_id, feature)
        if region is None:
            return issue(f'Select the {name} area.', 'Select it', 'screen', area_id, feature)
        font = 'food' if food else area_id
        if font in ('mana', 'soul', 'capacity', 'food') and not screen_reader.can_read(font, round((window or {}).get('scale') or 1)):
            return issue(f'Teach the digits of the {name}.', 'Teach them', 'screen', area_id, feature)
        if area_id in ('ring', 'boots') or area_id.startswith(SLOT):
            if self.screen.reference(area_id, region) is None:
                what = 'worn-out boots' if area_id == 'boots' else f'the empty {name}'
                return issue(f'Keep a picture of {what}.', 'Show', 'screen', area_id, feature)
        return None

    def _setup_issues(self):
        """What is not set up among the things that are switched on."""
        values, on, found = self.runtime_settings, self._on(), []
        problem = None
        try:
            active_flow(values['routine'], on)
        except FlowError as exc:
            problem = exc.problems
        if problem:
            found.append(issue('Your flow has 1 problem.' if len(problem) == 1 else f'Your flow has {len(problem)} problems.',
                               'Show', 'flow', None, 'rune'))
        elif 'rune' in on:
            spells = {phase.spell.key for phase in to_flow(values['routine']).phases if phase.spell}
            found += [issue(f'The bot cannot press {key}: choose another hotkey.', 'Change it', 'activities', 'cast', 'rune')
                      for key in sorted(spells) if not valid_key(key, combinations=True)]
        for area_id, feature in self.needed_areas(on).items():
            if feature:
                found.append(self._area_issue(area_id, feature))
        if 'restock' in on:
            roles = load_roles()
            missing = [name.lower() for role, name in ROLES.items() if not roles[role]]
            if missing:
                found.append(issue(f"Choose your {' and '.join(filter(None, (', '.join(missing[:-1]), missing[-1])))}.", 'Choose', 'screen', 'containers', 'restock'))
        for own_id, (item, keeps) in self._own_in_use(on).items():
            feature, sub, name = f'own:{own_id}', f'own:{own_id}', item['name'].strip() or 'Your block'
            problem = own_problem(item, on)
            if item['kind'] == 'notify' and notify.keys() is None:
                found.append(issue(f'{name}: save your Pushover keys in the Keychain.', 'Show how', 'activities', sub, feature))
            if item['kind'] != 'notify' and not item['hotkey']:
                found.append(issue(f'{name}: choose its hotkey.', 'Choose', 'activities', sub, feature))
            for key in filter(None, (item['hotkey'], item.get('offHotkey'))):
                if not valid_key(key, combinations=True):
                    found.append(issue(f'{name}: the bot cannot press {key}.', 'Change it', 'activities', sub, feature))
            if problem:
                found.append(issue(f'{name}: {problem}.', 'Change it', 'activities', sub, feature))
            if 'off' in keeps and not item.get('offHotkey') and not (values.get('ring_region') or values.get('boots_region')):
                found.append(issue(f'{name}: choose the hotkey that takes it off.', 'Choose', 'activities', sub, feature))
        if 'ring' in on:
            if not values['ring_key']:
                found.append(issue('Choose the hotkey that puts a ring on.', 'Choose', 'activities', 'ring', 'ring'))
            elif not valid_key(values['ring_key'], combinations=True):
                found.append(issue(f"The bot cannot press {values['ring_key']}.", 'Change it', 'activities', 'ring', 'ring'))
        if 'food' in on:
            keys = [food['key'] for food in values['foods'] if food['key']]
            if not keys:
                found.append(issue('Add a food with its hotkey.', 'Add it', 'activities', 'food', 'food'))
            found += [issue(f'The bot cannot press {key} for food.', 'Change it', 'activities', 'food', 'food')
                      for key in keys if not valid_key(key)]
        if 'chat' in on and not values['chat_messages']:
            found.append(issue('Add at least one message to write.', 'Add it', 'activities', 'chat', 'chat'))
        if sys.platform != 'darwin':
            found += [issue(f'{activities.NAMES[feature]} needs macOS.', None, None, None, feature)
                      for feature in activities.MAC_ONLY if feature in on]
        return [one for one in found if one]

    def _window_issues(self):
        """Areas chosen in a Tibia window of another size or scale point at the wrong pixels."""
        current = self._game_signature()
        if current is None:
            return [issue('Tibia is not open, or its window is minimized.')]
        if self.follow_window(current) and (found := self._setup_issues()):
            return found
        areas = [area_id for area_id in self.needed_areas() if self.screen.region(area_id)[0]]
        return [issue(f"Tibia's window has another size now: is the {self.screen.name(area_id)} area still right?",
                      'Check it', 'screen', area_id) for area_id in areas if self.screen.region(area_id)[1] != current]

    def start_issues(self):
        """Everything that keeps the bot from starting, with the settings as they are now."""
        if self._area_note and not config.areas_in_window_space():
            return [issue(self._area_note)]
        if not self._on():
            return [issue('Switch on at least one activity.', 'Show', 'activities')]
        return self._setup_issues() or self._window_issues()

    def feature_status(self, feature):
        """(text, nothing to do for the user) about one activity."""
        text = self._feature_issues.get(feature)
        if text:
            return text, False
        if not self.bot_running or not (feature.startswith('own:') or self.runtime_settings[f'{feature}_enabled']):
            return 'Set up', True
        text = self.live_status.get(feature, 'Waiting for first action')
        return text, not (self.live_status.get(f'{feature}_paused') or text.startswith('Could not run:'))

    # --- the session

    @property
    def starting(self):
        return self._start_job is not None

    @property
    def active(self):
        return self.bot_running or self.starting

    def start_bot(self):
        self.start_refused = None
        if self.active:
            self.start_refused = 'A session is already running'
            return
        if self._worker and self._worker.is_alive():
            self.start_refused = 'The last session is still stopping'
            return
        if self.screen.test and not self.screen.test['done']:
            self.start_refused = 'Finish or cancel the test first'
            return
        issues = self.start_issues()
        if issues:
            self.start_refused = ' '.join(found['text'] for found in issues)
            self.log(f'Start refused: {self.start_refused}')
            return
        self.log(f'Starting in {COUNTDOWN} seconds')
        self._count_down(COUNTDOWN)

    def _count_down(self, seconds):
        self._start_job, self.countdown_left = None, seconds
        if seconds:
            self._start_job = self.after(1000, lambda: self._count_down(seconds - 1))
        else:
            self._launch()

    def _launch(self):
        # Edits made during the countdown must also be valid before any game input.
        if not self._on() or self._setup_issues():
            self.log('Start cancelled: what is switched on needs setup')
            self._stopped()
            return
        self._stop_event.clear()
        self.bot_running, self.live_status = True, {}
        mac = sys.platform == 'darwin'
        self.runner = BotRunner(self.feature_manager, self.ring_bot, lambda: self.runtime_settings, lambda: self._ready,
                                self._stop_event, self.log, get_context=(lambda: self.observer.context) if mac else None,
                                on_incident=lambda reason, kind, details: incidents.report(reason, details, kind=kind),
                                game_state=incidents.game_state if mac else None,
                                client=client_restart.Client() if mac else None)
        self._next_history_save = time.monotonic() + SAVE_HISTORY_SECONDS
        self._last_tick = time.monotonic()
        self._worker = threading.Thread(target=self._bot_loop, name='bot-loop', daemon=True)
        self._worker.start()
        threading.Thread(target=self._watchdog, args=(self._worker,), name='bot-watchdog', daemon=True).start()

    def stop_bot(self):
        if self.starting:
            self.after_cancel(self._start_job)
            self._start_job = None
            self.log('Start cancelled')
        elif self.bot_running and self.runner:
            self.runner.record.end_by_user(self.runner)
            for block in self.runner.blocks:
                block.stopped()
        self._stop_event.set()
        self.bot_running = False
        self.observer.close()
        if not (self._worker and self._worker.is_alive()):
            self._stopped()

    def _stopped(self):
        self.bot_running, self.live_status = False, {}
        if self.runner and self.runner.record.ended:
            history.save(self.runner.record)
        draft = self.runtime_settings.get('routine_draft')
        if draft is not None and not self.starting:
            self.save_routine(draft=draft)      # edits that were not applied are for the next session
        else:
            self.refresh()

    def retry(self):
        if self.runner:
            self.runner.retry_spells.set()
            self.runner.retry_rings.set()
            self.log('Trying again, as you asked')

    def _watchdog(self, worker):
        """A frozen bot logs nothing: record every thread's stack once it stalls."""
        reported = False
        while worker.is_alive() and not self._stop_event.is_set():
            time.sleep(5)
            stalled = time.monotonic() - self._last_tick
            if stalled >= WATCHDOG_SECONDS and not reported:
                reported = True
                incidents.dump_stacks(f'Bot loop frozen for {stalled:.0f} s')
                incidents.report(f'Bot loop frozen for {stalled:.0f} s (stacks in session.log)', kind='frozen')
            elif stalled < WATCHDOG_SECONDS and reported:
                reported = False
                write_session_log('Bot loop running again')

    def _show_status(self, status):
        if self.bot_running:
            self.live_status = status

    def _bot_loop(self):
        """The inputs, on their own thread."""
        self.log('Bot running')
        runner = self.runner
        next_status = next_diagnostic = next_game_check = 0
        game_watch = incidents.GameWatch()
        try:
            while not self._stop_event.is_set():
                self._last_tick = time.monotonic()
                with self.input_lock:
                    runner.tick()
                now = time.monotonic()
                if now >= next_game_check and sys.platform == 'darwin':
                    next_game_check = now + 5
                    try:
                        lost = game_watch.update(incidents.game_state())
                    except Exception as exc:
                        lost = None
                        write_session_log(f'Game watch failed: {exc!r}')
                    if lost and runner.relogger and runner.relogger.restarting:
                        write_session_log(f'Game watch: {lost}; expected, the bot restarts Tibia')
                    elif lost:
                        self.log(lost)
                        incidents.report(lost, runner.diagnostic_snapshot(), kind='game_lost')
                if now >= next_status:
                    self.post(self._show_status, runner.status_snapshot())
                    next_status = now + 0.25
                if now >= next_diagnostic:
                    write_session_log('Scheduler: ' + json.dumps(runner.diagnostic_snapshot(), sort_keys=True))
                    next_diagnostic = now + 15
                self._stop_event.wait(0.05)
        except Exception as exc:
            self.log(f'Bot stopped after an error: {exc}')
            write_session_log('Bot loop traceback:\n' + traceback.format_exc())
            try:
                details = runner.diagnostic_snapshot()
            except Exception as snapshot_exc:
                details = {'snapshot_failed': repr(snapshot_exc)}
            details['traceback'] = traceback.format_exc()
            incidents.report(f'Bot stopped after an error: {exc!r}', details, kind='bot_crash')
            runner.record.end('Stopped after an error', str(exc), bad=True)
        finally:
            self._stop_event.set()
            runner.idle.activity.cancel('Bot stopped')
            self.keyboard.release_owned_keys()
            self.observer.close()
            self.log('Bot stopped')
            self.post(self._stopped)

    def close(self):
        write_session_log('MiniBot closed by the user')
        self.screen.cancel_test()
        self.stop_bot()
        if self._worker:
            self._worker.join(2)        # let it release its keys
        self._closing = True

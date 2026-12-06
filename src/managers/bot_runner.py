"""Schedule small actions on one input thread and publish observable progress."""

import math
import threading
import time
import traceback
import re
import pyautogui

from src import screen_reader
from src.managers.food_manager import choose_food
from src.session_activity import SessionActivity
from src.game_context import GameContext
from src.session_log import write_session_log
from src.relogin import Relogger
from src.auto_boots import BootsWatch


WINDDOWN_UNREADABLE_SECONDS = 600   # worn boots: log out anyway if soul stays unreadable this long
FEATURES = ('food', 'ring', 'rune', 'fish', 'tab', 'logout', 'timer', 'boots', 'relog', 'dance', 'chat')


def duration(seconds):
    seconds = max(0, math.ceil(seconds))
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f'{hours}h {minutes:02d}m'
    return f'{minutes}m {seconds:02d}s' if minutes else f'{seconds}s'


def region_tuple(region):
    return tuple(region[key] for key in ('left', 'top', 'width', 'height')) if region else None


class ConfirmedReading:
    """Ignore one-frame glitches: a jump needs a second capture that agrees.

    "Agree" means within `tolerance`, because some numbers move on their own
    between captures: mana regenerates, so two exact matches in a row may
    never happen (that stalled spell confirmation). Small changes from the
    trusted value are accepted at once; a jump (a cast, or a misread frame)
    is trusted once the next capture lands near it. An unreadable capture
    clears the value at once: not knowing must pause actions immediately.
    """

    def __init__(self, required=2, tolerance=0):
        self.required = required
        self.tolerance = tolerance
        self.value = None
        self.candidate = None
        self.count = 0

    def _near(self, a, b):
        return a is not None and b is not None and abs(a - b) <= self.tolerance

    def update(self, reading):
        """Returns (trusted value, waiting); waiting means "keep the previous state"."""
        if reading is None:
            self.value, self.candidate, self.count = None, None, 0
            return None, False
        if self._near(reading, self.value):
            self.value, self.candidate, self.count = reading, None, 0
            return self.value, False
        self.count = self.count + 1 if self._near(reading, self.candidate) else 1
        self.candidate = reading
        if self.count >= self.required:
            self.value, self.candidate, self.count = reading, None, 0
            return self.value, False
        return self.value, True


class BotRunner:
    """No Tk calls and no fishing sleeps; each tick yields to the other features."""

    def __init__(self, features, rings, get_settings, get_ready, stop_event, log, clock=time.monotonic,
                 on_soul_stop=None, get_context=None, activity=None, confirmations=2, on_incident=None,
                 game_state=None, boots=None):
        self.features = features
        self.boots = boots or BootsWatch()
        # on_incident(reason, kind, details): screenshot + report of something going wrong
        self.on_incident = on_incident or (lambda reason, kind, details: None)
        self.rings = rings
        self.get_settings = get_settings
        self.get_ready = get_ready
        self.stop = stop_event
        self.log = log
        self.clock = clock
        self.started_at = clock()
        self.next_actions = dict.fromkeys(('food', 'rune', 'tab'), 0)
        self.next_safety = 0
        self.input_ready_at = 0
        self.last_errors = {}
        self.errors = {}
        self.intervals = {}
        self.last_enabled = set()
        self.last_inputs = {}
        self.retry_rings = threading.Event()
        self.on_soul_stop = on_soul_stop or (lambda: None)
        self.soul_stopped = False
        self.soul_state = 'unchecked'
        self.soul_value = None
        self.soul_reading = ConfirmedReading(confirmations)
        self.soul_details = ''
        self.mana_details = ''
        self._next_unreadable_save = {}
        self.next_soul_check = 0
        self.soul_config = None
        self.mana_value = None
        # Mana regenerates ~10 per half second between captures; a cast drops it by hundreds.
        self.mana_reading = ConfirmedReading(confirmations, tolerance=50)
        self.mana_watched = 0.0          # seconds mana was readable since the last cast
        self._last_mana_check = None
        self.next_mana_check = 0
        self.mana_config = None
        self.awaiting_mana = None
        self.mana_fault = False
        self.mana_cast_ready_at = 0
        self.retry_spells = threading.Event()
        self.spell_failures = 0          # refused casts in a row, for the retry back-off
        self.spell_retry_at = None
        self.guard_game_focus = get_context is not None
        self.get_context = get_context or (lambda: GameContext())
        self.activity = activity or SessionActivity(log, clock=clock,
                                                    controls=getattr(features, 'controls', pyautogui))
        self.last_rune_at = clock()       # start counts as a cast: no stall right after Start
        self.ring_stalled = False
        # Worn boots with "wait for soul": no more runes, no ring, alternate
        # spell only, and log out once soul reaches boots_soul_target.
        self.boots_winddown = False
        self.winddown_unreadable_since = None
        self.features.fishing_bot.reset()
        self.rings.reset()
        # game_state=None: no window checks (tests, other platforms); always in game.
        self.relogger = Relogger(lambda key: self.features.controls.press(key),
                                 lambda: self.features.logout_bot.logout('Server save break'),
                                 self.log, self._incident, game_state=game_state, clock=clock) if game_state else None

    def _alternate(self, values):
        """Cast the no-soul alternate spell instead of the rune."""
        return self.boots_winddown or bool(values.get('rune_soul_enabled') and self.soul_state == 'low')

    def enabled(self, feature, values):
        if self.soul_stopped and feature in ('rune', 'ring'):
            return False
        return values.get(f'{feature}_enabled', False) and feature in self.get_ready()

    def game_wait_reason(self, now=None):
        """Never spend game hotkeys/retries on another foreground application."""
        if not self.guard_game_focus:
            return None
        now = self.clock() if now is None else now
        context = self.get_context()
        if context is None or not 0 <= now - context.observed_at <= 1:
            return 'Waiting for fresh Tibia focus information'
        if not context.focused:
            return 'Waiting for Tibia to be focused'
        if not context.turn_ready:
            return 'Waiting for the game; close other fields or dialogs'
        return None

    def draft_wait_reason(self, feature, values):
        context = self.get_context()
        if not self.activity.waiting_for_draft and not (context and context.chat_draft):
            return None
        if feature == 'food':
            keys = [food['key'] for food in values['foods'] if food['key']]
        elif feature == 'rune':
            keys = [values['rune_fallback_key'] if self._alternate(values) else values['rune_key']]
        elif feature == 'ring':
            keys = [values['ring_key']]
        else:
            keys = []
        # Function keys cannot submit or append to the abandoned/user draft.
        # Printable keys, Enter, fishing clicks, and tab changes remain blocked.
        safe = bool(keys) and all(re.fullmatch(r'f(?:[1-9]|1[0-9]|2[0-4])', key.strip().lower()) for key in keys)
        return None if safe else f'Clear the chat draft before {feature} input'

    def _check_soul(self, values, now):
        """Gate rune inputs on a confident number; never infer zero from a failed read."""
        if not self.boots_winddown and (not values.get('rune_soul_enabled') or not values.get('rune_enabled')):
            self.soul_state = 'unchecked'
            self.soul_config = None
            return
        signature = (values.get('soul_region'), values['rune_soul_minimum'], values['rune_soul_mode'])
        if signature != self.soul_config:
            self.soul_config = signature
            self.next_soul_check = 0
        if now < self.next_soul_check or (self.soul_stopped and not self.boots_winddown):
            return
        self.next_soul_check = now + 1
        previous = self.soul_state
        try:
            region = region_tuple(values.get('soul_region'))
            raw, details, _ = self._read_number(region, 'soul') if region else (None, 'Select the soul count area', 0)
            self.soul_details = details
            value, waiting = self.soul_reading.update(raw)
            if waiting:
                return   # a new number needs a second, agreeing capture first
            self.soul_value = value
            self.soul_state = 'unknown' if value is None else ('low' if value < values['rune_soul_minimum'] else 'ready')
            self.errors.pop('soul', None)
        except Exception as exc:
            self.soul_value = None
            self.soul_state = 'unknown'
            self.report_error('soul', exc, now)
        if self.soul_state != previous:
            self.next_actions['rune'] = 0
            if self.boots_winddown:
                pass   # _boots_winddown_done reports the progress towards the soul target
            elif self.soul_state == 'unknown':
                self.log(f'Soul count unreadable ({self.soul_details}); rune casting paused')
                self._incident(f'Soul count unreadable ({self.soul_details})', 'soul_unreadable')
            elif self.soul_state == 'low':
                self.log(f"Soul {self.soul_value} is below the {values['rune_soul_minimum']} needed for a rune")
            elif previous in ('low', 'unknown'):
                self.log(f'Soul recovered to {self.soul_value}; rune casting resumed')
        if self.soul_state == 'low' and values['rune_soul_mode'] == 'stop' and not self.boots_winddown:
            self.soul_stopped = True
            self.log('Soul is low: stopped rune making and ring replenishment')
            self._incident('Soul is low: stopped rune making and ring replenishment', 'soul_stop')
            self.on_soul_stop()

    def _ring_stall_changed(self, values, now):
        """Rune making on but no rune cast for ring_stall_minutes: take the ring off.

        Whatever stops the casting (paused spells, low soul, unreadable numbers,
        focus away), a ring left on burns its charges for nothing. The next
        rune cast brings ring replenishment back. Returns True on a change.
        """
        minutes = values.get('ring_stall_minutes') or 4
        stalled = self.boots_winddown or (bool(values.get('rune_enabled')) and now - self.last_rune_at >= minutes * 60)
        if stalled == self.ring_stalled:
            return False
        self.ring_stalled = stalled
        self.rings.empty_frames = self.rings.nonempty_frames = 0
        self.rings.removal_attempts = 0
        self.rings.next_removal = 0
        if stalled:
            action = ('taking the ring off' if (values.get('ring_unequip_key') or '').strip()
                      else 'no unequip hotkey set, so the ring stays on')
            if self.boots_winddown:
                self.log(f'Boots worn out: no more runes, so no ring; {action}')
            elif now - self.last_inputs.get('rune', float('-inf')) < minutes * 60:
                # Only the alternate spell (soul low): expected, not an incident.
                self.log(f'Only the alternate spell for {minutes} min: pausing ring replenishment; {action}')
            else:
                self.log(f'No rune cast for {minutes} min: pausing ring replenishment; {action}')
                self._incident(f'No rune cast for {minutes} min', 'rune_stall')
        else:
            self.log('Rune cast again: ring replenishment resumed')
        return True

    def _read_number(self, region, font):
        """Read via the screen reader; keep the capture of an unreadable number.

        One image per font per 30 s at most, so a long outage cannot fill the disk.
        """
        value, details, count = screen_reader.read_region(region, font)
        image = screen_reader.last_captures.pop(font, None)
        if value is None and image is not None and self.clock() >= self._next_unreadable_save.get(font, 0):
            self._next_unreadable_save[font] = self.clock() + 30
            try:
                path = screen_reader.save_debug_image(f'unreadable_{font}', image)
                write_session_log(f'{font.title()} unreadable: {details}; capture saved to {path}')
            except OSError:
                pass
        return value, details, count

    def _rune_allowed(self, values):
        if self.boots_winddown:
            return bool((values.get('rune_fallback_key') or '').strip())
        if not values.get('rune_soul_enabled'):
            return True
        return self.soul_state == 'ready' or (self.soul_state == 'low' and values['rune_soul_mode'] == 'alternate')

    def _check_mana(self, values, now):
        if not values.get('rune_mana_enabled') or not self.enabled('rune', values):
            self.mana_config = None
            self.awaiting_mana = None
            self.mana_fault = False
            return
        signature = values.get('mana_region')
        if signature != self.mana_config or self.retry_spells.is_set():
            self.mana_config = signature
            self.next_mana_check = 0
            self.awaiting_mana = None
            self.mana_fault = False
            self.spell_failures, self.spell_retry_at = 0, None
            self.retry_spells.clear()
        if self.mana_fault and self.spell_retry_at is not None and now >= self.spell_retry_at:
            # The usual causes (no blank runes, no capacity) get fixed in the
            # game: try again by itself instead of idling until a click.
            self.mana_fault, self.awaiting_mana, self.spell_retry_at = False, None, None
            self.log('Spells: trying again after the refused cast')
        if now < self.next_mana_check:
            return
        self.next_mana_check = now + 0.5
        raw, waiting = None, False
        try:
            region = region_tuple(values.get('mana_region'))
            raw, details, _ = self._read_number(region, 'mana') if region else (None, 'Select the mana area', 0)
            self.mana_details = details
            value, waiting = self.mana_reading.update(raw)
            if not waiting:
                self.mana_value = value
            self.errors.pop('mana', None)
        except Exception as exc:
            self.mana_value = None
            self.report_error('mana', exc, now)
        since_last = now - self._last_mana_check if self._last_mana_check is not None else 0
        self._last_mana_check = now
        if self.awaiting_mana is not None:
            before, cost, sent_at = self.awaiting_mana
            if self.mana_value is not None and self.mana_value <= before - max(1, cost * 0.5):
                self.awaiting_mana = None
                self.spell_failures = 0
            elif raw is not None and not waiting:
                # Count only time in which mana could actually be read. Checks
                # run every 0.5 s while Tibia is focused; while focus is away or
                # the area is covered nothing is counted, so returning to the
                # game cannot look like "5 seconds without a mana drop". A new
                # number still waiting for its confirming capture decides nothing.
                self.mana_watched += min(since_last, 0.5)
                if self.mana_watched >= 5 and not self.mana_fault:
                    self.mana_fault = True
                    self.spell_failures += 1
                    delay = min(300, 60 * 2 ** (self.spell_failures - 1))   # 1, 2, 4, then every 5 min
                    self.spell_retry_at = now + delay
                    self.log(f'Spells paused: the game did not cast (mana did not drop). Check blank runes, '
                             f'capacity and the spell hotkey. Trying again in {delay // 60} min.')
                    self._incident(f'Spells paused: mana did not drop after a cast (refusal {self.spell_failures})',
                                   'spells_paused')

    def _mana_cost(self, values):
        return values.get('rune_fallback_mana_cost' if self._alternate(values) else 'rune_mana_cost')

    def _mana_allows(self, values, now):
        cost = self._mana_cost(values)
        return (not self.mana_fault and self.awaiting_mana is None and now >= self.mana_cast_ready_at
                and self.mana_value is not None and cost is not None and cost > 0 and self.mana_value >= cost)

    def _incident(self, reason, kind):
        try:
            details = self.diagnostic_snapshot()
        except Exception as exc:   # a report must never stop the bot
            details = {'snapshot_failed': repr(exc)}
        try:
            self.on_incident(reason, kind, details)
        except Exception as exc:
            write_session_log(f'Incident hook failed: {exc!r}')

    def report_error(self, feature, exc, now):
        self.errors[feature] = str(exc)
        if now - self.last_errors.get(feature, float('-inf')) >= 5:
            self.log(f'{feature.title()}: {exc}')
            write_session_log(f'{feature.title()} error traceback:\n' +
                              ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
            self._incident(f'{feature.title()} error: {exc!r}', f'error_{feature}')
            self.last_errors[feature] = now

    def _relog(self, values, now):
        """Track whether the character is in game; sit out server save (09:55-10:15).

        Returns False while out of the game: then no other game input is sent.
        """
        if self.relogger is None:
            return True
        try:
            result = self.relogger.step({**values, 'relog_enabled': self.enabled('relog', values)},
                                        self.get_context(), now)
        except Exception as exc:
            self.report_error('relog', exc, now)
            return True
        if result == 'back':
            # Time logged out is not a rune stall, and the game needs a moment after loading.
            self.last_rune_at = now
            # The game needs a moment after loading, and Escapes close login pop-ups until +15 s.
            self.input_ready_at = max(self.input_ready_at, now + 17)
            self.errors.pop('relog', None)
        return self.relogger.in_game

    def _end_session(self, values, message, reason, kind):
        """Stop, log out (if in game) and, when chosen, put the Mac to sleep."""
        self.stop.set()
        self.log(message)
        self._incident(reason, kind)
        if self.relogger is None or self.relogger.in_game:
            if self._bed_logout(values):
                pass
            elif self.features.timed_logout() is False:
                self.log('Logout: Tibia still shows the game after 3 tries')
                self._incident(f'{reason}: logout did not leave the game', 'logout_failed')
        else:   # the logout keys would press Enter on the login screen and log in
            self.log('Already out of the game: no logout keys needed')
        if values.get('timer_sleep_enabled'):
            self.log('Waiting for the logout, then putting the Mac to sleep')
            try:
                self.log(self.features.sleep_computer())
            except Exception as exc:
                self.report_error('timer', exc, self.clock())
        return False

    def _bed_logout(self, values):
        """Offline training in bed instead of Cmd+L, when chosen; False means use Cmd+L."""
        bed = region_tuple(values.get('bed_region'))
        if not values.get('bed_training_enabled'):
            return False
        if not bed:
            self.log('Bed: no bed selected; logging out without training')
            return False
        if self.guard_game_focus and not self.get_context().focused:
            self.log('Bed: Tibia is not in front; logging out without training')
            return False
        try:
            if self.features.bed_logout((bed[0] + bed[2] / 2, bed[1] + bed[3] / 2), self.log):
                return True
        except Exception as exc:
            self.report_error('timer', exc, self.clock())
        self.log('Bed: could not start offline training; logging out normally')
        self._incident('Offline training in bed did not start; logged out with Cmd+L', 'bed_failed')
        return False

    def _safety(self, values, now):
        if self.enabled('timer', values) and now - self.started_at >= values['logout_timer_minutes'] * 60:
            return self._end_session(values, 'Session time reached. Logging out.',
                                     'Session time reached: logging out', 'session_timer')
        in_game = self._relog(values, now)
        if not in_game:
            # Logged out: nothing to protect, and the login screen's colours
            # must not look like a player (a "danger logout" there would press Enter).
            return False
        if self.boots_winddown:
            ending = self._boots_winddown_done(values, now)
            if ending:
                return self._end_session(values, *ending)
        elif self.enabled('boots', values) and region_tuple(values.get('boots_region')):
            try:
                if self.boots.check(region_tuple(values['boots_region']), now):
                    if not self._start_boots_winddown(values, now):
                        return self._end_session(values, 'Soft boots worn out. Logging out.',
                                                 f'Soft boots worn out (match {self.boots.score:.3f}): logging out',
                                                 'boots_worn')
                self.errors.pop('boots', None)
            except Exception as exc:
                self.report_error('boots', exc, now)
        if self.enabled('logout', values) and now >= self.next_safety and now >= self.input_ready_at:
            self.next_safety = now + 1
            try:
                if self.features.check_safety():
                    self.stop.set()
                    self.log('Danger detected. Logged out.')
                    self._incident('Danger detected in the battle list: logged out', 'danger_logout')
                    return False
                self.errors.pop('logout', None)
            except Exception as exc:
                self.report_error('logout', exc, now)
        return not self.stop.is_set()

    def _start_boots_winddown(self, values, now):
        """Worn boots: stop runes and the ring, keep the alternate spell, wait for soul.

        Returns False when that is not possible (turned off, no soul area): then log out now.
        """
        if not values.get('boots_soul_wait_enabled'):
            return False
        target = values.get('boots_soul_target') or 200
        if not region_tuple(values.get('soul_region')):
            self.log('Boots: no soul area selected, so not waiting for soul')
            return False
        self.boots_winddown = True
        self.winddown_unreadable_since = None
        self.next_soul_check = 0
        self.soul_state = 'unchecked'
        self.soul_value = None    # a number read before now must not end the wait
        self.next_actions['rune'] = 0
        spell = ('casting the alternate spell only' if (values.get('rune_fallback_key') or '').strip()
                 else 'no alternate spell hotkey, so no spells')
        self.boots.status = f'Boots worn out · waiting for soul {target}, then logging out'
        self.log(f'Soft boots worn out: stopped runes and rings, {spell}; '
                 f'logging out when soul reaches {target}')
        self._incident(f'Soft boots worn out (match {self.boots.score:.3f}): waiting for soul {target}',
                       'boots_worn')
        return True

    def _boots_winddown_done(self, values, now):
        """(message, reason, kind) once it is time to log out, else None."""
        target = values.get('boots_soul_target') or 200
        if not values.get('boots_soul_wait_enabled'):
            return ('Soft boots worn out; soul wait turned off. Logging out.',
                    'Soft boots worn out: soul wait turned off, logging out', 'boots_worn')
        if self.soul_value is not None and self.soul_state != 'unknown':
            self.winddown_unreadable_since = None
            self.boots.status = f'Boots worn out · soul {self.soul_value}/{target}, then logging out'
            if self.soul_value >= target:
                return (f'Soul reached {self.soul_value}. Soft boots worn out: logging out.',
                        f'Soft boots worn out: soul {self.soul_value} reached, logging out', 'boots_worn')
            return None
        if self.winddown_unreadable_since is None:
            self.winddown_unreadable_since = now
        waited = now - self.winddown_unreadable_since
        self.boots.status = f'Boots worn out · soul unreadable for {duration(waited)}'
        if waited >= WINDDOWN_UNREADABLE_SECONDS:
            return ('Soft boots worn out and soul unreadable for 10 min. Logging out.',
                    'Soft boots worn out: soul unreadable for 10 min, logging out', 'boots_worn')
        return None

    def _sync_edits(self, values, now):
        if not values['rune_enabled'] and not values['ring_enabled']:
            self.soul_stopped = False
        enabled = {feature for feature in FEATURES if self.enabled(feature, values)}
        self.activity.sync(values, enabled, now)
        for feature in ('food', 'rune', 'tab'):
            interval = (values[f'{feature}_interval'], values[f'{feature}_interval_max'])
            if feature in self.intervals and interval != self.intervals[feature]:
                self.next_actions[feature] = now + self.features.random_interval(interval[0], interval[1] or interval[0])
            self.intervals[feature] = interval
            if feature in enabled and feature not in self.last_enabled:
                self.next_actions[feature] = 0
                if feature == 'rune':
                    self.last_rune_at = now
        if 'boots' not in enabled:
            self.boots.reset()
            if self.boots_winddown:
                self.boots_winddown = False
                self.next_actions['rune'] = 0
                self.log('Worn boots turned off: waiting for soul cancelled, runes and rings resume')
        if 'ring' not in enabled or self.retry_rings.is_set():
            self.rings.reset()
            self.retry_rings.clear()
        if 'fish' not in enabled and ('fish' in self.last_enabled or self.features.fishing_bot.input_pending):
            self.features.fishing_bot.cancel(clear_cursor=self.game_wait_reason(now) is None)
        elif 'fish' in enabled and 'fish' not in self.last_enabled:
            self.features.fishing_bot.reset()
        self.last_enabled = enabled

    def _scheduled_action(self, feature, values, now):
        if feature in ('food', 'rune') and self.game_wait_reason() is not None:
            return
        if feature == 'food':
            foods = [food for food in values['foods'] if food['key']]
            if values['food_read_counts']:
                index, _ = choose_food(foods, lambda region: screen_reader.read_region(region, 'food'))
            else:
                index = 0 if foods else None
            if self.stop.is_set():
                return
            if self.game_wait_reason() is not None:
                return
            if index is not None:
                self.features.eat_food(foods[index]['key'].lower())
                self.last_inputs['food'] = self.clock()
                self.log(f"Food: pressed {foods[index]['key']}")
            else:
                self.log('Food: no food available')
        elif feature == 'rune':
            alternate = self._alternate(values)
            key = values['rune_fallback_key'] if alternate else values['rune_key']
            if not key:
                return
            self.features.make_rune(key)
            self.last_inputs['rune'] = self.clock()
            if not alternate:
                # Rings serve rune making: the alternate spell does not keep the ring on.
                self.last_rune_at = self.clock()
            self.log(f"{'Alternate spell' if alternate else 'Runes'}: pressed {key}")
            if values.get('rune_mana_enabled'):
                sent_at = self.clock()
                self.awaiting_mana = (self.mana_value, self._mana_cost(values), sent_at)
                self.mana_watched = 0.0
                # Input spacing prevents rapid duplicates; mana, rather than an
                # estimated regeneration interval, determines when a spell is ready.
                self.mana_cast_ready_at = sent_at + 2
                return
            if alternate:
                self.next_actions[feature] = self.clock() + values['rune_fallback_interval']
                return
        else:
            self.features.auto_tab()
            self.last_inputs['tab'] = self.clock()
            self.log('Switched browser tab')
            # The next tab may have different water positions and ring contents.
            self.features.fishing_bot.reset()
            self.rings.empty_frames = 0
            self.rings.nonempty_frames = 0
            self.next_soul_check = 0
            self.soul_state = 'unchecked'
            self.next_mana_check = 0
            self.mana_value = None
            # A tab change is not evidence that a pending cast spent mana.
            if self.awaiting_mana is not None:
                self.mana_fault = True
                self.spell_retry_at = self.clock() + 60
            self.input_ready_at = self.clock() + 0.5
        low = values[f'{feature}_interval']
        high = values[f'{feature}_interval_max'] or low
        self.next_actions[feature] = self.clock() + self.features.random_interval(low, high)

    def _fish_step(self, values, now):
        try:
            result = self.features.fishing_bot.step(
                values['fish_key'], lambda: not self.stop.is_set() and self.get_settings()['fish_enabled']
                and self.game_wait_reason() is None, now=now)
            self.errors.pop('fish', None)
            if result in ('rod', 'cast'):
                self.last_inputs['fish'] = self.clock()
            if result == 'no_water':
                self.log('Fishing: no water found; retrying in 10 seconds')
        except Exception as exc:
            self.features.fishing_bot.cancel()
            self.features.fishing_bot.next_cycle = now + 5
            self.report_error('fish', exc, now)

    def tick(self):
        """Run at most one routine input action, keeping rod selection exclusive."""
        if self.stop.is_set():
            return
        values, now = self.get_settings(), self.clock()
        self._sync_edits(values, now)
        if not self._safety(values, now):
            return
        if self.activity.input_pending:
            self.activity.step(self.get_context(), now)
            return
        if self.activity.waiting_for_draft:
            self.activity.step(self.get_context(), now)
        game_wait = self.game_wait_reason(now)
        fishing = self.features.fishing_bot
        if fishing.input_pending:
            if game_wait is None and self.draft_wait_reason('fish', values) is None:
                self._fish_step(values, now)
            return
        if now < self.input_ready_at:
            return
        # Reading numbers sends no input, and the window capture sees Tibia
        # even when another app covers it: keep reading while focus is away,
        # so a cast's mana drop is seen even if you switch apps right after.
        self._check_soul(values, now)
        self._check_mana(values, now)
        if self.stop.is_set():
            return
        if self.enabled('ring', values) and game_wait is None and self.draft_wait_reason('ring', values) is None:
            if self._ring_stall_changed(values, now):
                return
            unequip_key = (values.get('ring_unequip_key') or '').strip()
            if self.ring_stalled and not unequip_key:
                self.rings.status = 'Runes stalled: not re-equipping (set an unequip hotkey to take the ring off)'
            if self.ring_stalled and unequip_key:
                try:
                    if self.rings.remove_cycle(unequip_key, region_tuple(values.get('ring_region')),
                                               lambda: not self.stop.is_set() and self.get_settings()['ring_enabled']
                                               and self.game_wait_reason() is None, now=now):
                        self.last_inputs['ring'] = self.clock()
                        self.log(f"Rings: pressed {unequip_key} to take the ring off "
                                 f"(attempt {self.rings.removal_attempts}/3)")
                        return
                    self.errors.pop('ring', None)
                except Exception as exc:
                    self.report_error('ring', exc, now)
        if (self.enabled('ring', values) and not self.ring_stalled and game_wait is None
                and self.draft_wait_reason('ring', values) is None):
            try:
                was_paused = self.rings.paused
                sent = self.rings.run_cycle(values['ring_key'], region_tuple(values.get('ring_region')),
                                            lambda: not self.stop.is_set() and self.get_settings()['ring_enabled']
                                            and self.game_wait_reason() is None, now=now)
                self.errors.pop('ring', None)
                if self.rings.paused and not was_paused:
                    self.log(self.rings.status)
                    self._incident(f'Rings paused: {self.rings.status}', 'rings_paused')
                elif was_paused and not self.rings.paused:
                    self.log('Rings: trying again after the pause')
                if sent:
                    self.last_inputs['ring'] = self.clock()
                    self.log(f"Rings: equip attempt {self.rings.attempts}/3, pressed {values['ring_key']}")
                    return
            except Exception as exc:
                self.report_error('ring', exc, now)
        for feature in ('food', 'rune', 'tab'):
            if self.stop.is_set():
                return
            if feature != 'tab' and game_wait is not None:
                continue
            if self.draft_wait_reason(feature, values) is not None:
                continue
            if feature == 'rune' and feature in self.errors and now < self.next_actions[feature]:
                continue
            mana_driven = feature == 'rune' and values.get('rune_mana_enabled')
            if feature == 'tab' and self.awaiting_mana is not None and not self.mana_fault:
                continue
            if self.enabled(feature, values) and (mana_driven or now >= self.next_actions[feature]):
                if feature == 'rune' and not self._rune_allowed(values):
                    continue
                if mana_driven and not self._mana_allows(values, now):
                    continue
                try:
                    self._scheduled_action(feature, values, now)
                    self.errors.pop(feature, None)
                except Exception as exc:
                    self.next_actions[feature] = now + 5
                    self.report_error(feature, exc, now)
                return
        if self.stop.is_set():
            return
        if self.awaiting_mana is None or self.mana_fault:
            performed = self.activity.step(self.get_context(), self.clock())
            if performed or self.activity.input_pending:
                return
        if (self.enabled('fish', values) and not self.stop.is_set() and game_wait is None
                and self.draft_wait_reason('fish', values) is None):
            self._fish_step(values, now)

    def diagnostic_snapshot(self):
        values, now = self.get_settings(), self.clock()
        match = self.rings.last_match
        return {
            'elapsed_seconds': round(now - self.started_at, 1),
            'enabled': sorted(feature for feature in FEATURES if self.enabled(feature, values)),
            'game_wait': self.game_wait_reason(now),
            'activity': self.activity.active['kind'] if self.activity.active else None,
            'draft_pending': self.activity.waiting_for_draft,
            'rings': {
                'stalled_removal': self.ring_stalled,
                'paused': self.rings.paused, 'attempts': self.rings.attempts, 'status': self.rings.status,
                'match': {'score': match.score, 'raw_score': match.raw_score, 'offset': match.offset} if match else None,
                'capture_seconds_ago': round(now - self.rings.last_capture_at, 1)
                if self.rings.last_capture_at is not None else None,
            },
            'mana': {'value': self.mana_value, 'awaiting_cast': self.awaiting_mana, 'fault': self.mana_fault,
                     'details': self.mana_details},
            'boots_winddown': self.boots_winddown,
            'soul': {'state': self.soul_state, 'value': self.soul_value, 'details': self.soul_details},
            'last_input_seconds_ago': {name: round(now - sent, 1) for name, sent in self.last_inputs.items()},
            'next_actions_in_seconds': {name: round(due - now, 1) for name, due in self.next_actions.items()},
        }

    def status_snapshot(self):
        values, now = self.get_settings(), self.clock()
        result = {'elapsed': duration(now - self.started_at)}
        result.update(self.activity.status(now))
        for feature in ('food', 'rune', 'tab'):
            result[feature] = f"Next action in {duration(self.next_actions[feature] - now)}"
        result['ring'] = self.rings.status
        result['ring_paused'] = self.rings.paused
        result['rune_paused'] = self.soul_stopped or (values.get('rune_soul_enabled') and (
            self.soul_state == 'unknown' or (self.soul_state == 'low' and values['rune_soul_mode'] != 'alternate')))
        result['fish'] = self.features.fishing_bot.status
        result['boots'] = self.boots.status
        result['logout'] = 'Monitoring battle list' if self.next_safety else 'Waiting for first safety check'
        result['relog'] = self.relogger.status if self.relogger else 'Watching for server save'
        result['timer'] = f"Logout in {duration(values['logout_timer_minutes'] * 60 - (now - self.started_at))}"
        if self.boots_winddown:
            result['rune'] = (f"Boots worn out · alternate spell in {duration(self.next_actions['rune'] - now)}"
                              if self._rune_allowed(values) else 'Boots worn out · no alternate spell hotkey, runes stopped')
            result['ring'] = f'Boots worn out: no runes, so no ring · {self.rings.status}'
        elif self.soul_stopped:
            result['rune'] = result['ring'] = 'Stopped because soul is low'
        elif values.get('rune_soul_enabled'):
            if self.soul_state == 'unknown':
                result['rune'] = 'Soul count unreadable; rune casting paused'
            elif self.soul_state == 'low':
                soul = f"Soul {self.soul_value}/{values['rune_soul_minimum']}"
                result['rune'] = (f"{soul} · alternate spell in {duration(self.next_actions['rune'] - now)}"
                                  if values['rune_soul_mode'] == 'alternate' else f'{soul} · waiting for soul')
            elif self.soul_state == 'ready':
                result['rune'] = f"Soul {self.soul_value} · {result['rune'].lower()}"
        for feature, error in self.errors.items():
            result[feature] = f'Could not run: {error}'
        result['mana_fault'] = self.mana_fault
        if values.get('rune_mana_enabled') and not self.soul_stopped and self._rune_allowed(values):
            if self.mana_fault:
                retry = (f"; trying again in {duration(self.spell_retry_at - now)}"
                         if self.spell_retry_at is not None else "")
                result['rune'] = f'Spells paused: the game did not cast (blank runes? capacity?){retry}'
            elif self.mana_value is None:
                result['rune'] = 'Mana unreadable; spell casting paused'
            elif self.awaiting_mana is not None:
                result['rune'] = f'Mana {self.mana_value} · waiting to confirm the cast spent mana'
            else:
                cost = self._mana_cost(values)
                kind = 'alternate spell' if self._alternate(values) else 'rune'
                state = 'ready' if cost is not None and self.mana_value >= cost else 'waiting for mana'
                result['rune'] = f'Mana {self.mana_value}/{cost} · {kind} · {state}'
            result['rune_paused'] = self.mana_fault or self.mana_value is None
            if (values.get('rune_soul_enabled') or self.boots_winddown) and self.soul_value is not None:
                result['rune'] = f"Soul {self.soul_value} · {result['rune']}"
        for feature in ('food', 'rune', 'ring', 'fish', 'tab'):
            draft_wait = self.draft_wait_reason(feature, values)
            if draft_wait and self.enabled(feature, values) and not (feature == 'ring' and self.rings.paused):
                result[feature] = draft_wait
        result['game_waiting'] = (self.game_wait_reason(now)
                                  if any(self.enabled(feature, values) for feature in ('food', 'rune', 'ring', 'fish'))
                                  else None)
        if result['game_waiting']:
            for feature in ('food', 'rune', 'ring', 'fish'):
                if self.enabled(feature, values) and not (feature == 'ring' and self.rings.paused):
                    result[feature] = result['game_waiting']
        return result

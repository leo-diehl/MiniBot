"""Schedule small actions on one input thread and publish observable progress."""

import math
import threading
import time
import traceback
import re
from copy import deepcopy

import pyautogui

from src import screen_reader
from src.managers.food_manager import choose_food
from src.session_activity import SessionActivity
from src.game_context import GameContext
from src.session_log import write_session_log
from src.relogin import Relogger
from src.auto_boots import BootsWatch
from src.boots_swap import MAX_ATTEMPTS, RECHECK_SECONDS, BootsSwap
from src.game_mouse import slot_and_backpack
from src.restock import LOOK_SECONDS, Done, Failed, Restock
from src.flow import SENSORS, FlowEngine, FlowError
from src.flow_settings import SUPPLY_SENSORS, active_flow


FEATURES = ('food', 'ring', 'rune', 'fish', 'tab', 'logout', 'timer', 'boots', 'relog', 'dance', 'chat', 'restock')


def duration(seconds):
    seconds = max(0, math.ceil(seconds))
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f'{hours}h {minutes:02d}m'
    return f'{minutes}m {seconds:02d}s' if minutes else f'{seconds}s'


def region_tuple(region):
    return tuple(region[key] for key in ('left', 'top', 'width', 'height')) if region else None


# A pop-up over the game (the Anniversary Calendar opens by itself) takes the
# focus from the chat box and swallows every hotkey until it is closed.
POPUP_SECONDS = 5              # the chat box has been without focus this long
POPUP_IDLE_SECONDS = 30        # never while you are at the keyboard or mouse
POPUP_RETRY_SECONDS = 10
POPUP_ATTEMPTS = 3             # then it is not a pop-up: you turned the chat off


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
    """No Tk calls and no fishing sleeps; each tick yields to the other features.

    What to cast, when the ring is worn and what is paused come from the
    current phase of the flow (src/flow.py); this class reads the sensors the
    phase needs, moves the flow along and sends the input.
    """

    def __init__(self, features, rings, get_settings, get_ready, stop_event, log, clock=time.monotonic,
                 on_untick=None, get_context=None, activity=None, confirmations=2, on_incident=None,
                 game_state=None, boots=None, boots_swap=None, restock=None):
        self.features = features
        self.boots = boots or BootsWatch()
        self.boots_swap = boots_swap or BootsSwap()
        self.boots_off_tries = 0
        self.restock = restock or Restock()
        self.supplies = None             # the last View of the containers, None before the first look
        self.blanks_reading = ConfirmedReading(confirmations)
        self.next_supply_look = 0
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
        # on_untick(features, reason): turn these features' switches off for the user
        self.on_untick = on_untick or (lambda features, reason: None)
        self.soul_state = 'unchecked'    # 'unchecked' (not read yet), 'unknown' (unreadable) or 'read'
        self.soul_value = None
        self.soul_reading = ConfirmedReading(confirmations)
        self.soul_details = ''
        self.mana_details = ''
        self._next_unreadable_save = {}
        self.next_soul_check = 0
        self.soul_config = None
        self.mana_value = None
        self.mana_checked = False        # mana_value is a result, not "nobody looked yet"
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
        self.chat_seen = False            # the chat box had the focus: losing it means something
        self.popup_since = None
        self.popup_attempts = 0
        self.next_popup_try = 0
        self.last_rune_at = clock()       # start counts as a cast: no stall right after Start
        self.ring_stalled = False
        values = get_settings()
        self.saved_flow = deepcopy(values.get('flow'))
        self.engine = FlowEngine(active_flow(values, self._all_switched_on(values)), self.started_at)
        self.features.fishing_bot.reset()
        self.rings.reset()
        # game_state=None: no window checks (tests, other platforms); always in game.
        self.relogger = Relogger(lambda key: self.features.controls.press(key),
                                 lambda: self.features.logout_bot.logout('Server save break'),
                                 self.log, self._incident, game_state=game_state, clock=clock) if game_state else None

    @property
    def phase(self):
        return self.engine.phase

    def switched_on(self, feature, values):
        """On and set up, whatever the phase says."""
        return bool(values.get(f'{feature}_enabled', False)) and feature in self.get_ready()

    def _all_switched_on(self, values):
        return {feature for feature in FEATURES if self.switched_on(feature, values)}

    def enabled(self, feature, values):
        return feature not in self.phase.paused and self.switched_on(feature, values)

    def _sync_flow(self, values, now):
        """Follow edits to the cards or the saved flow without restarting the session."""
        saved = values.get('flow')
        if saved is not None and saved == self.saved_flow:
            return
        try:
            flow = active_flow(values, self._all_switched_on(values))
        except FlowError as exc:
            self.report_error('flow', exc, now)    # keep running the last good flow
            return
        self.errors.pop('flow', None)
        self.saved_flow = deepcopy(saved)
        change = self.engine.replace(flow, now)
        if change:
            self._phase_changed(change, values, {})

    def _readings(self, now):
        """Sensor values for the flow. A sensor nobody looked at is left out, never guessed."""
        readings = {'session_minutes': (now - self.started_at) / 60,
                    'phase_minutes': (now - self.engine.entered_at) / 60,
                    'minutes_since_rune': (now - self.last_rune_at) / 60}
        if self.soul_state != 'unchecked':
            readings['soul'] = self.soul_value
        if self.mana_checked:
            readings['mana'] = self.mana_value
        if self.phase.task == 'restock':
            readings['restocked'] = isinstance(self.restock.result, Done)
            readings['restock_failed'] = isinstance(self.restock.result, Failed)
        elif self.supplies is not None:
            readings.update(capacity=self.supplies.capacity, finished_runes=self.supplies.finished,
                            blanks=self.blanks_reading.value)
        if self.boots.worn is not None:
            readings['boots_worn'] = self.boots.worn
            if self._pair_needed(self.get_settings()):
                if self.boots_swap.out:          # else still looking for a pair
                    readings['boots_out'] = True
            elif self.boots.fine or self.phase.boots == 'off':
                readings['boots_out'] = False
        return readings

    def _advance(self, values, now, readings=None):
        """Move the flow along. Returns False once that ended the session."""
        readings = self._readings(now) if readings is None else readings
        changes = self.engine.step(readings, now)
        for change in changes:
            self._phase_changed(change, values, readings)
        if self.phase.ends_session:
            return False
        if changes:
            self._sync_features(values, now)    # the new phase may pause or resume some
        return True

    def _phase_changed(self, change, values, readings):
        self.next_actions['rune'] = 0
        if change.source.boots != change.target.boots:
            self.boots_off_tries = 0
            self.boots.next_check = 0            # act on the boots now, not at the next 10 s check
        self._forget_supplies()
        if change.target.task == 'restock':
            self.restock.reset()
        elif change.source.task == 'restock':
            self.retry_spells.set()              # a cast refused for want of blanks is over
            if isinstance(self.restock.result, Failed):
                self.log(f'Restock: {self.restock.result.reason}')
            elif self.restock.result:
                self.log(f'Restock: {self.restock.status.lower()}')
        reason = change.reason[:1].upper() + change.reason[1:]
        kind = change.transition.incident if change.transition else None
        if change.target.ends_session:
            self._end_session(values, f'{reason}. Logging out.', f'{reason}: logging out', kind or 'flow_end')
            return
        spell = change.target.spell
        if spell is not None and spell.makes_rune and change.target.ring == 'with_runes':
            # Back to making runes (soul recovered): a fresh start like Start, so the ring
            # goes back on now instead of waiting for the first rune cast.
            self.last_rune_at = self.clock()
        if 'soul' not in change.target.cast_needs:
            # Soul only decides when to leave this phase: wait for a fresh count (a rune may just have used some).
            self.soul_state, self.soul_value, self.next_soul_check = 'unchecked', None, 0
        conditions = change.transition.when if change.transition else ()
        seen = ', '.join(f'{SENSORS[c.sensor].label} {readings[c.sensor]}' for c in conditions
                         if SENSORS[c.sensor].readable and readings.get(c.sensor) is not None)
        self.log(f'{change.source.label} → {change.target.label}: {change.reason}' + (f' ({seen})' if seen else ''))
        if kind:
            self._incident(f'{reason}: now {change.target.label}', kind)
        if change.target.untick_paused:
            self.on_untick(change.target.paused, change.reason)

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

    def _close_popup(self, now):
        """Escape when the chat box lost the focus by itself; True when a key was sent."""
        context = self.get_context()
        if (not self.guard_game_focus or context is None or not 0 <= now - context.observed_at <= 1
                or not context.focused or not context.turn_ready):
            self.popup_since = None
            return False
        if context.chat_ready:
            if self.popup_attempts:
                self.log('Pop-up closed: the game takes keys again')
                self.retry_spells.set()          # a cast it swallowed says nothing about blanks
                self.retry_rings.set()
            self.chat_seen, self.popup_since, self.popup_attempts = True, None, 0
            return False
        if not self.chat_seen:
            return False
        if self.popup_since is None:
            self.popup_since = now
        if (now - self.popup_since < POPUP_SECONDS or now < self.next_popup_try
                or now - context.last_user_input < POPUP_IDLE_SECONDS):
            return False
        if self.popup_attempts >= POPUP_ATTEMPTS:
            self.log('The chat box is still without focus after 3 tries; leaving it')
            self.chat_seen, self.popup_attempts = False, 0
            return False
        self.popup_attempts += 1
        self.next_popup_try = now + POPUP_RETRY_SECONDS
        self.log(f'Something covers the game: pressing Escape (try {self.popup_attempts}/{POPUP_ATTEMPTS})')
        if self.popup_attempts == 1:
            self._incident('A pop-up took the keys; closing it with Escape', 'popup')
        self.features.controls.press('escape')
        return True

    def draft_wait_reason(self, feature, values):
        context = self.get_context()
        if not self.activity.waiting_for_draft and not (context and context.chat_draft):
            return None
        if feature == 'food':
            keys = [food['key'] for food in values['foods'] if food['key']]
        elif feature == 'rune':
            if self.phase.spell is None:
                return None
            keys = [self.phase.spell.key]
        elif feature == 'ring':
            keys = [values['ring_key']]
        else:
            keys = []
        # Function keys cannot submit or append to the abandoned/user draft.
        # Printable keys, Enter, fishing clicks, and tab changes remain blocked.
        safe = bool(keys) and all(re.fullmatch(r'f(?:[1-9]|1[0-9]|2[0-4])', key.strip().lower()) for key in keys)
        return None if safe else f'Clear the chat draft before {feature} input'

    def _check_soul(self, values, now):
        """Read soul while the phase uses it; a failed read is 'unknown', never zero."""
        if 'soul' not in self.engine.flow.sensors(self.phase.id):
            self.soul_state, self.soul_value, self.next_soul_check = 'unchecked', None, 0
            return
        if values.get('soul_region') != self.soul_config:
            self.soul_config = values.get('soul_region')
            self.next_soul_check = 0
        if now < self.next_soul_check:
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
            self.soul_state = 'unknown' if value is None else 'read'
            self.errors.pop('soul', None)
        except Exception as exc:
            self.soul_value = None
            self.soul_state = 'unknown'
            self.report_error('soul', exc, now)
        if self.soul_state != previous and 'soul' in self.phase.cast_needs:
            self.next_actions['rune'] = 0
            if self.soul_state == 'unknown':
                self.log(f'Soul count unreadable ({self.soul_details}); rune casting paused')
                self._incident(f'Soul count unreadable ({self.soul_details})', 'soul_unreadable')
            elif previous == 'unknown':
                self.log(f'Soul readable again: {self.soul_value}')

    def _ring_stall_changed(self, values, now):
        """Should the ring be off now? Returns True when that changed.

        The phase decides: "off" at once, "on" always, or "with_runes": off
        while Runes is on but no rune was cast for ring_stall_minutes. Whatever
        stops the casting (paused spells, low soul, unreadable numbers, focus
        away), a ring left on burns its charges for nothing. The next rune
        cast brings ring replenishment back.
        """
        minutes = values.get('ring_stall_minutes') or 4
        policy = self.phase.ring
        stalled = policy == 'off' or (policy == 'with_runes' and bool(values.get('rune_enabled'))
                                      and now - self.last_rune_at >= minutes * 60)
        if stalled == self.ring_stalled:
            return False
        self.ring_stalled = stalled
        self.rings.empty_frames = self.rings.nonempty_frames = 0
        self.rings.removal_attempts = 0
        self.rings.next_removal = 0
        if not stalled:
            self.log('Ring replenishment resumed')
            return True
        action = ('taking the ring off' if policy == 'off' or (values.get('ring_unequip_key') or '').strip()
                  else 'no unequip hotkey set, so the ring stays on')
        if policy == 'off':
            self.log(f'{self.phase.label}: no ring in this phase; {action}')
        elif now - self.last_inputs.get('rune', float('-inf')) < minutes * 60:
            # Only a spell that makes no rune (soul low): expected, not an incident.
            self.log(f'Only the alternate spell for {minutes} min: pausing ring replenishment; {action}')
        else:
            self.log(f'No rune cast for {minutes} min: pausing ring replenishment; {action}')
            self._incident(f'No rune cast for {minutes} min', 'rune_stall')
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

    def _ring_coming(self, values, now):
        """The ring slot was seen empty and the ring is being put on: runes wait for it."""
        rings = self.rings
        return (self.enabled('ring', values) and not self.ring_stalled and not rings.paused
                and (rings.empty_frames > 0 or (rings.attempts > 0 and now < rings.next_equip)))

    def _rune_allowed(self):
        """The phase has a spell, and the numbers it depends on can be read."""
        return self.phase.spell is not None and not (
            'soul' in self.phase.cast_needs and self.soul_value is None)

    @property
    def _mana_driven(self):
        return self.phase.spell is not None and self.phase.spell.mana is not None

    def _check_mana(self, values, now):
        waited_for = 'mana' in self.engine.flow.sensors(self.phase.id)    # also while Runes is paused
        if not waited_for and not (self.engine.flow.uses_mana and self.enabled('rune', values)):
            self.mana_checked = False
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
                self.mana_checked = True
            self.errors.pop('mana', None)
        except Exception as exc:
            self.mana_value = None
            self.mana_checked = True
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
                    self.chat_seen = True        # worth an Escape even if the chat was never seen
                    delay = min(300, 60 * 2 ** (self.spell_failures - 1))   # 1, 2, 4, then every 5 min
                    self.spell_retry_at = now + delay
                    self.log(f'Spells paused: the game did not cast (mana did not drop). Check blank runes, '
                             f'capacity and the spell hotkey. Trying again in {delay // 60} min.')
                    self._incident(f'Spells paused: mana did not drop after a cast (refusal {self.spell_failures})',
                                   'spells_paused')

    def _mana_allows(self, now):
        return (not self.mana_fault and self.awaiting_mana is None and now >= self.mana_cast_ready_at
                and self.mana_value is not None and self.mana_value >= self.phase.spell.mana)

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

    def _pair_needed(self, values):
        """Why a charged pair has to go on now, or None. Not while the phase keeps the boots off."""
        if self.phase.boots == 'off' or not self.switched_on('boots', values):
            return None
        if self.boots.empty:
            return 'No boots on'
        return 'Boots worn out' if self.boots.worn and values.get('boots_swap_enabled') else None

    def _forget_supplies(self):
        self.supplies, self.next_supply_look = None, 0
        self.blanks_reading.update(None)

    def _check_supplies(self, values, now):
        """Look at the containers while the phase waits for something in them. Sends no input."""
        if (self.phase.task == 'restock' or not self.switched_on('restock', values)
                or not SUPPLY_SENSORS & self.engine.flow.sensors(self.phase.id)):
            self._forget_supplies()
            return
        if now < self.next_supply_look:
            return
        self.next_supply_look = now + LOOK_SECONDS
        try:
            view = self.restock.look(region_tuple(values.get('capacity_region')))
            _, waiting = self.blanks_reading.update(view.blanks)
            if waiting and self.supplies is None:
                self.next_supply_look = now + 1
                return                   # the first count needs a second look that agrees
            self.supplies = view
            self.errors.pop('restock', None)
        except Exception as exc:
            self._forget_supplies()
            self.next_supply_look = now + LOOK_SECONDS
            self.report_error('restock', exc, now)

    def _move_supplies(self, values, now):
        """One step of a restocking phase. Returns whether the mouse was used."""
        if self.phase.task != 'restock':
            return False
        if not self.switched_on('restock', values):
            self.restock.result = self.restock.result or Failed('Rune restocking is switched off or not set up')
            return False
        try:
            moved = self.restock.step(region_tuple(values.get('capacity_region')), self.features.drag_item, now, self.log)
            self.errors.pop('restock', None)
        except Exception as exc:
            self.restock.error(exc, now)
            self.report_error('restock', exc, now)
            return False
        if moved:
            self.last_inputs['restock'] = self.clock()
        return moved

    def _check_boots(self, values, now):
        """What is in the boots slot, and is there a pair to put on? Sends no input."""
        region = region_tuple(values.get('boots_region'))
        if not region or not self.switched_on('boots', values):
            return
        try:
            self.boots.check(region, now)
            needed = self._pair_needed(values)
            if needed and not self.boots_swap.out:
                self.boots_swap.look(now)
                if self.boots_swap.out:
                    self.log(f'{needed}: {self.boots_swap.reason}')
            elif self.boots.fine:
                if self.boots_swap.attempts and not self.boots_swap.out:
                    self.log('Boots: the new pair is on')
                self.boots_swap.reset()
            self.errors.pop('boots', None)
        except Exception as exc:
            self.report_error('boots', exc, now)

    def _move_boots(self, values, now):
        """Put a pair on, or take the boots off in a phase without them. Returns whether the mouse was used."""
        if not self.switched_on('boots', values) or not region_tuple(values.get('boots_region')):
            return False
        needed = self._pair_needed(values)
        resting = self.phase.boots == 'off' and self.boots.fine and self.boots_off_tries < MAX_ATTEMPTS
        if not resting and not (needed and self.boots_swap.ready):
            return False
        slot, backpack = slot_and_backpack('boots', region_tuple(values['boots_region']))
        try:
            if resting:
                self.boots_off_tries += 1
                self.log(f'{self.phase.label}: taking the soft boots off (try {self.boots_off_tries}/{MAX_ATTEMPTS})')
                self.features.drag_item(slot, backpack)
            elif not self.boots_swap.swap(slot, self.features.drag_item, now):
                return False
            else:
                self.log(f'{needed}: putting on a pair from the backpack (try {self.boots_swap.attempts}/{MAX_ATTEMPTS})')
        except Exception as exc:
            self.report_error('boots', exc, now)
        self.boots.recheck(self.clock() + RECHECK_SECONDS)
        self.last_inputs['boots'] = self.clock()
        return True

    def _safety(self, values, now):
        # Session time also counts while logged out; nothing else can be known then.
        if not self._advance(values, now, {'session_minutes': (now - self.started_at) / 60}):
            return False
        in_game = self._relog(values, now)
        if not in_game:
            # Logged out: nothing to protect, and the login screen's colours
            # must not look like a player (a "danger logout" there would press Enter).
            self.engine.restart_holds()
            return False
        self._check_boots(values, now)
        if not self._advance(values, now):
            return False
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

    def _interval(self, feature, values):
        """(seconds, maximum or None, phase it belongs to), or None when no interval drives it."""
        if feature != 'rune':
            return values[f'{feature}_interval'], values[f'{feature}_interval_max'], None
        spell = self.phase.spell
        return (spell.interval, spell.interval_max, self.phase.id) if spell and spell.interval else None

    def _sync_edits(self, values, now):
        if not self.switched_on('boots', values):
            self.boots.reset()
            self.boots_swap.reset()
        self._sync_flow(values, now)
        self._sync_features(values, now)

    def _sync_features(self, values, now):
        """Start, stop or reschedule features after an edit or a phase change."""
        enabled = {feature for feature in FEATURES if self.enabled(feature, values)}
        self.activity.sync(values, enabled, now)
        for feature in ('food', 'rune', 'tab'):
            interval = self._interval(feature, values)
            before = self.intervals.get(feature)
            # An edit restarts the countdown; a new phase brings its own spell and casts at once.
            if before and interval and interval != before and interval[2] == before[2]:
                self.next_actions[feature] = now + self.features.random_interval(interval[0], interval[1] or interval[0])
            self.intervals[feature] = interval
            if feature in enabled and feature not in self.last_enabled:
                self.next_actions[feature] = 0
                if feature == 'rune':
                    self.last_rune_at = now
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
            spell = self.phase.spell
            self.features.make_rune(spell.key)
            self.last_inputs['rune'] = self.clock()
            if spell.makes_rune:
                # Rings serve rune making: other spells do not keep the ring on.
                self.last_rune_at = self.clock()
            self.log(f"{'Runes' if spell.makes_rune else 'Alternate spell'}: pressed {spell.key}")
            if self._mana_driven:
                sent_at = self.clock()
                self.awaiting_mana = (self.mana_value, spell.mana, sent_at)
                self.mana_watched = 0.0
                # Input spacing prevents rapid duplicates; mana, rather than an
                # estimated regeneration interval, determines when a spell is ready.
                self.mana_cast_ready_at = sent_at + 2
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
            self.soul_state, self.soul_value = 'unchecked', None
            self.next_mana_check = 0
            self.mana_value = None
            self.mana_checked = False
            # A tab change is not evidence that a pending cast spent mana.
            if self.awaiting_mana is not None:
                self.mana_fault = True
                self.spell_retry_at = self.clock() + 60
            self.input_ready_at = self.clock() + 0.5
        low, high, _ = self._interval(feature, values)
        self.next_actions[feature] = self.clock() + self.features.random_interval(low, high or low)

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
        if self._close_popup(now):
            return
        # Reading numbers sends no input, and the window capture sees Tibia
        # even when another app covers it: keep reading while focus is away,
        # so a cast's mana drop is seen even if you switch apps right after.
        self._check_soul(values, now)
        self._check_mana(values, now)
        self._check_supplies(values, now)
        if not self._advance(values, now) or self.stop.is_set():
            return
        mouse_free = game_wait is None and self.draft_wait_reason('boots', values) is None
        if mouse_free and (self._move_boots(values, now) or self._move_supplies(values, now)):
            return
        if self.enabled('ring', values) and game_wait is None and self.draft_wait_reason('ring', values) is None:
            if self._ring_stall_changed(values, now):
                return
            unequip_key = (values.get('ring_unequip_key') or '').strip()
            drag_off = None
            if self.phase.ring == 'off' and not unequip_key and mouse_free:
                drag_off = lambda: self.features.drag_item(*slot_and_backpack('ring', region_tuple(values['ring_region'])))
            if self.ring_stalled and not unequip_key and self.phase.ring != 'off':
                self.rings.status = 'Runes stalled: not re-equipping (set an unequip hotkey to take the ring off)'
            if self.ring_stalled and (unequip_key or drag_off):
                try:
                    if self.rings.remove_cycle(unequip_key, region_tuple(values.get('ring_region')),
                                               lambda: not self.stop.is_set() and self.get_settings()['ring_enabled']
                                               and self.game_wait_reason() is None, now=now, drag_off=drag_off):
                        self.last_inputs['ring'] = self.clock()
                        self.log(f"Rings: {f'pressed {unequip_key}' if unequip_key else 'dragged'} to take the ring off "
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
            mana_driven = feature == 'rune' and self._mana_driven
            if feature == 'tab' and self.awaiting_mana is not None and not self.mana_fault:
                continue
            if self.enabled(feature, values) and (mana_driven or now >= self.next_actions[feature]):
                if feature == 'rune' and not self._rune_allowed():
                    continue
                if feature == 'rune' and self._pair_needed(values) == 'No boots on' and not self.boots_swap.out:
                    continue             # boots first; gives up on them after about a minute
                if feature == 'rune' and self._ring_coming(values, now):
                    continue             # ring first; the ring bot gives up after 3 tries
                if mana_driven and not self._mana_allows(now):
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
            'flow': self.engine.snapshot(self._readings(now), now),
            'boots': {'worn': self.boots.worn, 'match': self.boots.score, 'out': self.boots_swap.out,
                      'spare_in_sight': self.boots_swap.ready, 'swap_tries': self.boots_swap.attempts},
            'restock': {'result': str(self.restock.result) if self.restock.result else None, 'status': self.restock.status,
                        'blanks': self.supplies.blanks if self.supplies else None,
                        'finished': self.supplies.finished if self.supplies else None,
                        'capacity': self.supplies.capacity if self.supplies else None},
            'soul': {'state': self.soul_state, 'value': self.soul_value, 'details': self.soul_details},
            'last_input_seconds_ago': {name: round(now - sent, 1) for name, sent in self.last_inputs.items()},
            'next_actions_in_seconds': {name: round(due - now, 1) for name, due in self.next_actions.items()},
        }

    def _paused_text(self):
        change = self.engine.last_change
        return f'Stopped because {change.reason}' if change else f'Paused: {self.phase.label}'

    def _rune_status(self, now):
        """(text, needs attention) for the Runes card."""
        spell = self.phase.spell
        if 'rune' in self.phase.paused:
            return self._paused_text(), True
        if 'soul' in self.phase.cast_needs and self.soul_value is None and self.soul_state == 'unknown':
            return 'Soul count unreadable; rune casting paused', True
        soul = ''
        if self.soul_value is not None:
            # "Soul 3/5" while the phase waits for a soul count, "Soul 120" otherwise.
            goals = [c.value for t in self.engine.flow.exits(self.phase.id) for c in t.when
                     if c.sensor == 'soul' and c.op == '>=']
            soul = f"Soul {self.soul_value}{f'/{min(goals)}' if goals else ''} · "
        if spell is None:
            return soul + self.phase.idle_note, True
        if not self._mana_driven:
            due = duration(self.next_actions['rune'] - now)
            text = soul + (f'next action in {due}' if spell.makes_rune else f'alternate spell in {due}')
            return text[0].upper() + text[1:], False
        if self.mana_fault:
            retry = f'; trying again in {duration(self.spell_retry_at - now)}' if self.spell_retry_at is not None else ''
            return soul + f'Spells paused: the game did not cast (blank runes? capacity?){retry}', True
        if self.mana_value is None:
            return soul + 'Mana unreadable; spell casting paused', True
        if self.awaiting_mana is not None:
            return soul + f'Mana {self.mana_value} · waiting to confirm the cast spent mana', False
        state = 'ready' if self.mana_value >= spell.mana else 'waiting for mana'
        return soul + f"Mana {self.mana_value}/{spell.mana} · {'rune' if spell.makes_rune else 'alternate spell'} · {state}", False

    def _restock_status(self):
        """(text, needs attention) for the Rune restocking card."""
        if self.phase.task == 'restock':
            return self.restock.status, isinstance(self.restock.result, Failed)
        failed = f'{self.restock.status} · ' if isinstance(self.restock.result, Failed) else ''
        if self.supplies is None:
            return failed + f'Not needed in this phase ({self.phase.label})', bool(failed)
        shown = [f'{name} {value if value is not None else "?"}' for name, value in
                 (('Blanks', self.supplies.blanks), ('finished', self.supplies.finished), ('capacity', self.supplies.capacity))]
        if self.supplies.work is None:
            return failed + 'The work bag is not in sight: open it, or restocking cannot start', True
        return failed + ' · '.join(shown), bool(failed) or self.supplies.blanks is None

    def status_snapshot(self):
        values, now = self.get_settings(), self.clock()
        result = {'elapsed': duration(now - self.started_at)}
        result.update(self.activity.status(now))
        for feature in ('food', 'rune', 'tab'):
            result[feature] = f"Next action in {duration(self.next_actions[feature] - now)}"
        result['ring'] = self.rings.status
        result['ring_paused'] = self.rings.paused
        result['fish'] = self.features.fishing_bot.status
        result['boots'] = self.boots.status
        needed = self._pair_needed(values)
        if needed and self.boots_swap.status and not self.boots_swap.out:
            result['boots'] = f'{needed} · {self.boots_swap.status}'
        elif self.phase.boots == 'off' and self.boots.empty:
            result['boots'] = f'Soft boots off: {self.phase.label}'
        elif self.phase.boots == 'off' and self.boots_off_tries >= MAX_ATTEMPTS and self.boots.fine:
            result['boots'] = 'Could not take the soft boots off (is the backpack full?)'
        elif self.boots.worn:
            # The phase's own way out ("soul 143/200"), not the ones every phase has (session time).
            ahead = next((t for t in self.engine.flow.exits(self.phase.id) if t.source == self.phase.id), None)
            result['boots'] = f"Boots worn out{f', {self.boots_swap.reason}' if self.boots_swap.out else ''} · {self.phase.label}" + (
                f" until {' and '.join(c.describe(self._readings(now)) for c in ahead.when)}" if ahead else '')
        result['restock'], result['restock_paused'] = self._restock_status()
        result['logout'] = 'Monitoring battle list' if self.next_safety else 'Waiting for first safety check'
        result['relog'] = self.relogger.status if self.relogger else 'Watching for server save'
        limits = [t.when[0].value for t in self.engine.flow.exits(self.phase.id) if len(t.when) == 1
                  and t.when[0].sensor == 'session_minutes' and self.engine.flow.phase(t.target).ends_session]
        result['timer'] = (f'Logout in {duration(min(limits) * 60 - (now - self.started_at))}' if limits
                           else 'No session time in this phase of your flow')
        result['timer_paused'] = not limits
        result['rune'], result['rune_paused'] = self._rune_status(now)
        if self.phase.ring == 'off':
            result['ring'] = f'{self.phase.label}: no ring · {self.rings.status}'
        for feature in self.phase.paused:
            result[feature] = self._paused_text()
        for feature, error in self.errors.items():
            result[feature] = f'Could not run: {error}'
        result['mana_fault'] = self.mana_fault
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
        result['flow'] = self.engine.snapshot(self._readings(now), now)
        return result

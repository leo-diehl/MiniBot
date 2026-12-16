"""Run one session: follow the flow and let the blocks act, one at a time."""

import queue
import re
import threading
import time
import traceback

import pyautogui

from src import activities, notify, screen_reader
from src.attempts import Attempts
from src.auto_boots import BootsWatch
from src.blocks.base import duration, region_tuple
from src.blocks.answering import Answering
from src.blocks.boots import Boots
from src.blocks.casting import Casting
from src.blocks.ending import Ending
from src.blocks.food import Food
from src.blocks.idle import Idle
from src.blocks.listening import Listening
from src.blocks.notifying import Notify
from src.blocks.restocking import Restocking
from src.blocks.press import Press
from src.blocks.ring import Ring
from src.blocks.slot import OwnSlot
from src.boots_swap import BootsSwap
from src.flow import BACK, FlowEngine, FlowError, Phase
from src.game_context import GameContext
from src.readings import ScreenNumber
from src.relogin import Relogger
from src.restock import Restock
from src.routine import active_flow
from src.sensors import SENSORS
from src.session_activity import SessionActivity
from src.session_log import write_session_log
from src.session_record import SessionRecord


FEATURES = tuple(activities.NAMES)

# A pop-up over the game (the Anniversary Calendar opens by itself) takes the
# focus from the chat box and swallows every hotkey until it is closed.
POPUP_SECONDS = 5              # the chat box has been without focus this long
POPUP_IDLE_SECONDS = 30        # never while you are at the keyboard or mouse
POPUP_RETRY_SECONDS = 10
POPUP_ATTEMPTS = 3             # then it is not a pop-up: you turned the chat off

CONTROL_SECONDS = 10           # the bot stands still this long after you clicked or typed from the page


OWN_BLOCKS = {'press': Press, 'slot': OwnSlot, 'notify': Notify}


class BotRunner:
    """No Tk calls and no sleeps; each tick yields to the other features.

    What to cast, when the ring is worn and what is paused come from the
    current phase of the flow (src/flow.py). This class moves the flow along and
    asks the blocks (src/blocks) in turn whether they want to act. What no flow can
    switch off is here too: Tibia in front, the chat draft, pop-ups and the relog.
    """

    def __init__(self, features, rings, get_settings, get_ready, stop_event, log, clock=time.monotonic,
                 get_context=None, activity=None, confirmations=2, on_incident=None,
                 game_state=None, boots=None, boots_swap=None, restock=None, chat=None, send=notify.send,
                 client=None):
        self.features = features
        # on_incident(reason, kind, details): screenshot + report of something going wrong
        self.on_incident = on_incident or (lambda reason, kind, details: None)
        self.get_settings = get_settings
        self.get_ready = get_ready
        self.stop = stop_event
        self.write_log = log
        self.clock = clock
        self.started_at = clock()
        self.input_ready_at = 0
        self.controlled_until = float('-inf')    # you use the game from the page
        self.last_errors = {}
        self.errors = {}
        self.last_inputs = {}            # {block: when it last used the keyboard or mouse}
        self.forget_references = threading.Event()   # a picture of the ring or boots slot was replaced
        self.soul = ScreenNumber(1, confirmations)
        # Mana regenerates ~10 per half second between captures; a cast drops it by hundreds.
        self.mana = ScreenNumber(0.5, confirmations, tolerance=50)
        self._numbers = {'soul': self.soul, 'mana': self.mana}
        self._next_unreadable_save = {}
        self.guard_game_focus = get_context is not None
        self.get_context = get_context or (lambda: GameContext())
        self.chat_seen = False            # the chat box had the focus: losing it means something
        self.popup_since = None
        self.escapes = Attempts(POPUP_ATTEMPTS, POPUP_RETRY_SECONDS)
        # Who goes first: the mouse jobs, then the ring, then food before the next spell.
        self.boots = Boots(self, boots or BootsWatch(), boots_swap or BootsSwap())
        self.restocking = Restocking(self, restock or Restock(), confirmations)
        self.ring = Ring(self, rings)
        self.food = Food(self)
        self.casting = Casting(self)
        self.idle = Idle(self, activity or SessionActivity(log, clock=clock, controls=getattr(features, 'controls', pyautogui)))
        self.listening = Listening(self, chat)
        self.notify = send               # (text, urgent) -> a Notice
        self.own = {}                    # {name: block} for those the user made
        self.answering = Answering(self)
        self.ending = Ending(self)
        self._asked = queue.SimpleQueue()       # what the user wants done, by the thread that does everything
        self.retry_spells, self.retry_rings = self.casting.retry, self.ring.retry
        values = get_settings()
        self._own_from = None
        self._make_own(values['routine'].get('own', []))
        self._flow_from = values['routine'], self._all_switched_on(values)
        self.engine = FlowEngine(active_flow(*self._flow_from), self.started_at)
        self.record = SessionRecord(self.engine.phase)
        # game_state=None: no window checks (tests, other platforms); always in game.
        # client: what quits and opens Tibia; only the app gives one, so nothing else can ever restart it.
        self.relogger = Relogger(lambda key: self.features.controls.press(key),
                                 lambda: self.features.logout_bot.logout('Server save break'),
                                 self.log, self.incident, game_state=game_state, clock=clock,
                                 client=client) if game_state else None

    def _make_own(self, items):
        """The user's own blocks, and who goes first: a potion before everything, a slot after the ring."""
        if items == self._own_from:
            return
        self._own_from, own = items, {}
        for item in items:
            kind, name = OWN_BLOCKS[item['kind']], f"own:{item['id']}"
            block = self.own.get(name)
            if not isinstance(block, kind) or block.item['name'] != item['name']:
                block = kind(self, item)
            block.item = item
            own[name] = block
        self.own = own
        presses = tuple(block for block in own.values() if isinstance(block, Press))
        slots = tuple(block for block in own.values() if isinstance(block, OwnSlot))
        notices = tuple(block for block in own.values() if isinstance(block, Notify))
        self.blocks = (self.listening, *notices, self.answering, *presses, self.boots, self.restocking, self.ring, *slots, self.food,
                       self.casting, self.idle)

    def log(self, message):
        """For the log and for "What happened"."""
        self.write_log(message)
        self.record.told(message)

    @property
    def phase(self):
        return self.engine.phase

    def block(self, name):
        return next(block for block in self.blocks if block.name == name)

    def number(self, sensor):
        """The ScreenNumber of this sensor, or None when it is not read that way."""
        return self._numbers.get(sensor)

    def sent(self, name):
        self.last_inputs[name] = self.clock()

    def switch(self, feature, values):
        own = self.own.get(feature)
        return not own.item.get('off') if own else bool(values.get(f'{feature}_enabled', False))

    def switched_on(self, feature, values):
        """On and set up, whatever the phase says."""
        return self.switch(feature, values) and feature in self.get_ready()

    def _all_switched_on(self, values):
        return {feature for feature in FEATURES if self.switched_on(feature, values)}

    def enabled(self, feature, values):
        here = self.phase.keeps(self.own[feature].item['id']) is not None if feature in self.own else feature not in self.phase.paused
        return here and self.switched_on(feature, values)

    def _sync_flow(self, values, now):
        """Follow edits to the routine and the switches without restarting the session."""
        source = values['routine'], self._all_switched_on(values)
        if source == self._flow_from:
            self._flow_from = source         # the same object again next time: nothing to compare
            return
        self._make_own(values['routine'].get('own', []))
        try:
            flow = active_flow(*source)
        except FlowError as exc:
            self.report_error('flow', exc, now)    # keep running the last good flow
            return
        self.errors.pop('flow', None)
        self._flow_from = source
        change = self.engine.replace(flow, now)
        if change:
            self._phase_changed(change, values, {})

    def readings(self, now):
        """Sensor values for the flow. A sensor nobody looked at is left out, never guessed."""
        values = self.get_settings()
        readings = {'session_minutes': (now - self.started_at) / 60,
                    'phase_minutes': (now - self.engine.entered_at) / 60}
        readings.update({name: number.value for name, number in self._numbers.items() if number.checked})
        for block in self.blocks:
            readings.update(block.readings(values, now))
        if self.relogger and self.switched_on('relog', values):
            out = self.relogger.out_since
            readings['out_minutes'] = 0 if out is None else (now - out) / 60
        return readings

    def _advance(self, values, now, readings=None):
        """Move the flow along. Returns False once that ended the session."""
        readings = self.readings(now) if readings is None else readings
        changes = self.engine.step(readings, now)
        for change in changes:
            self._phase_changed(change, values, readings)
        if self.phase.ends_session:
            return False
        if changes:
            self._sync_blocks(values, now)      # the new phase may pause or resume some
        return True

    def _phase_changed(self, change, values, readings):
        for block in self.blocks:
            block.phase_changed(change, self.clock())
        reason = change.reason[:1].upper() + change.reason[1:]
        kind = change.transition.incident if change.transition else None
        self.record.entered(change)
        if change.target.ends_session:
            self.ending.run(values, f'{reason}. Logging out.', f'{reason}: logging out', kind or 'flow_end')
            return
        if 'soul' not in change.target.cast_needs:
            # Soul only decides when to leave this phase: wait for a fresh count (a rune may just have used some).
            self.soul.forget()
        conditions = change.transition.when if change.transition else ()
        seen = ', '.join(f'{SENSORS[c.sensor].label} {readings[c.sensor]}' for c in conditions
                         if SENSORS[c.sensor].readable and readings.get(c.sensor) is not None)
        self.write_log(f'{change.source.label} → {change.target.label}: {change.reason}' + (f' ({seen})' if seen else ''))
        if kind:
            self.incident(f'{reason}: now {change.target.label}', kind)

    # --- what the user wants now

    def ask(self, function):
        """Run it at the next tick: go_on or log_out, from another thread."""
        self._asked.put(function)

    def go_on(self):
        """Leave a phase that only interrupts another one, like the one you talk in."""
        back = next((t for t in self.engine.flow.exits(self.phase.id) if t.target == BACK), None)
        if back:
            self.listening.no_answer_needed()
            self._phase_changed(self.engine.go(self.engine.target(back), 'you said so', self.clock()), self.get_settings(), {})

    def hands_on(self):
        """You use the game from the page (src/remote_control.py)."""
        now = self.clock()
        if not self.controlled(now):
            self.log('You control the game from the page: the bot waits')
        self.controlled_until = now + CONTROL_SECONDS

    def controlled(self, now):
        return now < self.controlled_until

    def _while_controlled(self, values, now):
        """No input of its own, but the session can still end: by its time, or by what is heard and seen."""
        self.popup_since = None             # what is open now, you opened
        self.idle.activity.cancel('You control the game')
        if not self._advance(values, now, {'session_minutes': (now - self.started_at) / 60}):
            return
        if self.relogger and not self.relogger.in_game:
            return
        for block in self.blocks:
            if block.always_looks:
                block.look(values, now)
        self._advance(values, now)

    def log_in_now(self):
        if self.relogger:
            self.relogger.log_in_now(self.clock())

    def restart_tibia(self):
        if self.relogger:
            self.relogger.restart_now(self.clock())

    def log_out(self):
        """End the session the way its flow does."""
        flow = self.engine.flow
        end = (next((phase for phase in (self.engine.target(t) for t in flow.exits(self.phase.id)) if phase.ends_session), None)
               or next((phase for phase in flow.phases if phase.ends_session), None)
               or Phase('end', 'End of session', ends_session=True))
        self._phase_changed(self.engine.go(end, 'you ended it', self.clock()), self.get_settings(), {})

    def game_wait_reason(self, now=None):
        """Never spend game hotkeys/retries on another foreground application."""
        now = self.clock() if now is None else now
        if self.controlled(now):
            return 'Waiting while you control the game'
        if not self.guard_game_focus:
            return None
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
            if self.escapes.count:
                self.log('Pop-up closed: the game takes keys again')
                self.retry_spells.set()          # a cast it swallowed says nothing about blanks
                self.retry_rings.set()
            self.chat_seen, self.popup_since = True, None
            self.escapes.clear()
            return False
        if not self.chat_seen:
            return False
        if self.popup_since is None:
            self.popup_since = now
        if (now - self.popup_since < POPUP_SECONDS or self.escapes.settling(now)
                or now - context.last_user_input < POPUP_IDLE_SECONDS):
            return False
        if self.escapes.used_up(now):
            self.log('The chat box is still without focus after 3 tries; leaving it')
            self.chat_seen = False
            self.escapes.clear()
            return False
        self.escapes.sent(now)
        self.log(f'Something covers the game: pressing Escape (try {self.escapes})')
        if self.escapes.count == 1:
            self.incident('A pop-up took the keys; closing it with Escape', 'popup')
        self.features.controls.press('escape')
        return True

    def draft_wait_reason(self, block, values):
        """Why this block may not send its keys while there is text in the chat box; block=None for the mouse."""
        context = self.get_context()
        if not self.idle.activity.waiting_for_draft and not (context and context.chat_draft):
            return None
        keys = block.keys(values) if block else []
        if keys is None:
            return None
        # Function keys cannot submit or append to the abandoned/user draft.
        # Printable keys, Enter, and tab changes remain blocked.
        safe = bool(keys) and all(re.fullmatch(r'f(?:[1-9]|1[0-9]|2[0-4])', key.strip().lower()) for key in keys)
        return None if safe else f"Clear the chat draft before {block.name if block else 'mouse'} input"

    def wants(self, name, values):
        """Does a rule of this phase, or a block, need this number read?"""
        return (name in self.engine.flow.sensors(self.phase.id)
                or any(name in block.numbers(values) for block in self.blocks))

    def look_at(self, name, values, now):
        """Look at a number when it is time to. Returns whether it looked."""
        number = self._numbers[name]
        number.follow(values.get(f'{name}_region'))
        if not number.due(now):
            return False
        try:
            region = region_tuple(number.region)
            value, details, _ = self._read_number(region, name) if region else (None, f'Select the {SENSORS[name].label} area', 0)
            number.saw(value, details, now)
            self.errors.pop(name, None)
        except Exception as exc:
            number.failed()
            self.report_error(name, exc, now)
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

    def incident(self, reason, kind):
        self.record.incident(reason, kind)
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
            self.incident(f'{feature.title()} error: {exc!r}', f'error_{feature}')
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
            for block in self.blocks:
                block.back_in_game(now)
            # The game needs a moment after loading, and Escapes close login pop-ups until +15 s.
            self.input_ready_at = max(self.input_ready_at, now + 17)
            self.errors.pop('relog', None)
        return self.relogger.in_game

    def _safety(self, values, now):
        # Session time also counts while logged out; nothing else can be known then.
        if not self._advance(values, now, {'session_minutes': (now - self.started_at) / 60}):
            return False
        in_game = self._relog(values, now)
        self.record.in_game(in_game, self.phase)
        if not in_game:
            self.engine.restart_holds()
            for block in self.blocks:
                if block.looks_while_out:       # a notification: it presses nothing
                    block.look(values, now)
            return False
        for block in self.blocks:
            if block.always_looks:
                block.look(values, now)
        if not self._advance(values, now):
            return False
        return not self.stop.is_set()

    def _sync_edits(self, values, now):
        if self.forget_references.is_set():
            self.forget_references.clear()
            for block in self.blocks:
                block.forget_pictures()
        self._sync_flow(values, now)
        self._sync_blocks(values, now)

    def _sync_blocks(self, values, now):
        for block in self.blocks:
            block.sync(values, now)

    def tick(self):
        """Run at most one routine input action."""
        if self.stop.is_set():
            return
        while not self._asked.empty() and not self.stop.is_set():
            self._asked.get()()
        if self.stop.is_set():
            return
        values, now = self.get_settings(), self.clock()
        self._sync_edits(values, now)
        if self.controlled(now):
            self._while_controlled(values, now)
            return
        if not self._safety(values, now):
            return
        busy = next((block for block in self.blocks if block.busy), None)
        if busy:
            busy.go_on(now)
            return
        if self.idle.activity.waiting_for_draft:
            self.idle.go_on(now)
        if now < self.input_ready_at or self._close_popup(now):
            return
        # Reading numbers sends no input, and the window capture sees Tibia
        # even when another app covers it: keep reading while focus is away,
        # so a cast's mana drop is seen even if you switch apps right after.
        for name, number in self._numbers.items():
            if not self.wants(name, values):
                number.forget()
        for block in self.blocks:
            if not block.always_looks:
                block.look(values, now)
        if not self._advance(values, now):
            return
        for block in self.blocks:
            if self.stop.is_set():
                return
            if block.held_up(values, now) is None and block.act(values, now):
                return

    def diagnostic_snapshot(self):
        values, now = self.get_settings(), self.clock()
        match = self.ring.slot.last_match
        return {
            'elapsed_seconds': round(now - self.started_at, 1),
            'enabled': sorted(feature for feature in FEATURES if self.enabled(feature, values)),
            'game_wait': self.game_wait_reason(now),
            'activity': self.idle.activity.active['kind'] if self.idle.activity.active else None,
            'draft_pending': self.idle.activity.waiting_for_draft,
            'rings': {
                'stalled_removal': self.ring.stalled,
                'paused': self.ring.slot.paused, 'attempts': self.ring.slot.equips.count, 'status': self.ring.slot.status,
                'match': {'score': match.score, 'raw_score': match.raw_score, 'offset': match.offset} if match else None,
                'capture_seconds_ago': round(now - self.ring.slot.last_capture_at, 1)
                if self.ring.slot.last_capture_at is not None else None,
            },
            'mana': {'value': self.mana.value, 'awaiting_cast': self.casting.awaiting, 'fault': self.casting.casts.paused,
                     'details': self.mana.details},
            'flow': self.engine.snapshot(self.readings(now), now),
            'boots': {'worn': self.boots.slot.worn, 'match': self.boots.slot.score, 'out': self.boots.spare.out,
                      'spare_in_sight': self.boots.spare.ready, 'swap_tries': self.boots.spare.tries.count},
            'restock': {'result': str(self.restocking.work.result) if self.restocking.work.result else None, 'status': self.restocking.work.status,
                        'blanks': self.restocking.supplies.blanks if self.restocking.supplies else None,
                        'finished': self.restocking.supplies.finished if self.restocking.supplies else None,
                        'capacity': self.restocking.supplies.capacity if self.restocking.supplies else None},
            'soul': {'state': self.soul.state, 'value': self.soul.value, 'details': self.soul.details},
            'last_input_seconds_ago': {name: round(now - sent, 1) for name, sent in self.last_inputs.items()},
            'next_actions_in_seconds': {block.name: round(block.next_at - now, 1) for block in (self.food, self.casting)},
        }

    def paused_text(self):
        change = self.engine.last_change
        return f'Stopped because {change.reason}' if change else f'Paused: {self.phase.label}'

    def status_snapshot(self):
        values, now = self.get_settings(), self.clock()
        result = {'elapsed': duration(now - self.started_at),
                  'relog': self.relogger.status if self.relogger else 'Watching for server save'}
        for block in self.blocks:
            try:
                result.update(block.status(values, now))
            except Exception as exc:        # a text is not worth stopping the bot (2026-12-15)
                self.report_error(block.name, exc, now)
                result[block.name] = f'Not known: {exc!r}'
        for feature in self.phase.paused:
            result[feature] = self.paused_text()
        for feature, error in self.errors.items():
            result[feature] = f'Could not run: {error}'
        with_hotkeys = [block for block in self.blocks if block.uses_hotkeys]
        game_wait = self.game_wait_reason(now)
        for block in with_hotkeys:
            waiting = game_wait or self.draft_wait_reason(block, values)
            if waiting and block.waiting_matters(values):
                result[block.name] = waiting
        result['game_waiting'] = game_wait if any(self.enabled(block.name, values) for block in with_hotkeys) else None
        result['flow'] = self.engine.snapshot(self.readings(now), now)
        return result

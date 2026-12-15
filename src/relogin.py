"""Sit out Tibia's daily server save (10:00 CET/CEST), then log back in.

A fixed schedule, Berlin time (CipSoft's), not depending on how the kick looks:
- 09:55  log out (Cmd+L, confirmed by the window title) and stay on the
         character list;
- until 10:15  press Down then Up every KEEPALIVE_SECONDS, or the character
         list goes back to the login screen. your character is the top row, so
         Down-Up always returns to it (Up-Down would not);
- from 10:15  press Enter until the window title is "Tibia - <character>"
         again (Enter also closes a "world offline" dialog; the next Enter
         retries). Tested live: Enter on the character list logs in.

Outside that routine, a character that was in game and drops out (the
server closing the connection, as on 2026-12-04 at 10:32) is logged back in
the same way after RECONNECT_DELAY seconds, for as long as it takes: after
RECONNECT_SLOW_AFTER seconds a try every RECONNECT_SLOW_SECONDS. The
"Connection lost" box ignores Enter, so its Ok is clicked first. MiniBot's own logouts (timer, worn boots) stop the bot
first, so they are never undone.

Logging in can open pop-ups over the game (the Anniversary Calendar on
2026-12-05; daily rewards, news). Escape closes them, and in the plain game
view it only drops a target, so after each relog Escape is pressed at
DISMISS_AFTER seconds.

When logging back in does not work for RESTART_AFTER seconds, Tibia is
restarted through its launcher, which installs an update first (see
client_restart.py): again after RESTART_EVERY seconds, at most MOST_RESTARTS
times for each time out of the game. While it restarts, the character counts as
out of the game, so nothing else is pressed.

Server save ends the client's "stay logged in" session, so at 10:15 Tibia is
on the login screen with an empty password (seen 2026-12-03). Before each
Enter, fill_login puts the Keychain password in that field when the login
screen shows (see login_screen.py). Keys go to the front app, so nothing is
pressed unless Tibia is in front.
"""

import time
from datetime import datetime
from zoneinfo import ZoneInfo

SERVER_SAVE_ZONE = ZoneInfo('Europe/Berlin')
LOGOUT_AT = (9, 55)
LOGIN_AT = (10, 15)
GIVE_UP_AT = (12, 15)
CHECK_SECONDS = 2
KEEPALIVE_SECONDS = 10
LOGOUT_RETRY_SECONDS = 30
QUICK_ATTEMPTS = 10            # Enter every QUICK_SECONDS at first...
QUICK_SECONDS = 20
SLOW_SECONDS = 120             # ...then every 2 min while the world is still down
RECONNECT_DELAY = 30           # after an unexpected disconnect
RECONNECT_SLOW_AFTER = 30 * 60   # a longer outage: keep trying, but less often
RECONNECT_SLOW_SECONDS = 10 * 60
RESTART_AFTER = 5 * 60         # of tries that did not work: then restart Tibia
RESTART_EVERY = 20 * 60
MOST_RESTARTS = 3
ASKED_SECONDS = 20             # to press Enter after you asked: Tibia comes to the front meanwhile
QUIT_SECONDS = 15              # then it is made to quit
LAUNCH_SECONDS = 3 * 60        # for the launcher to update and start the client
DISMISS_AFTER = (3, 6, 10, 15)  # seconds after being back in game: Escape for login pop-ups


def server_save_time():
    return datetime.now(SERVER_SAVE_ZONE)


def phase(when):
    """'play', 'break' (09:55-10:15) or 'login' (10:15-12:15), Berlin time."""
    local = when.astimezone(SERVER_SAVE_ZONE)
    now = (local.hour, local.minute)
    if LOGOUT_AT <= now < LOGIN_AT:
        return 'break'
    if LOGIN_AT <= now < GIVE_UP_AT:
        return 'login'
    return 'play'


class Relogger:
    """Call step() from the bot loop; it also tracks whether the character is in game."""

    def __init__(self, press, logout, log, incident, game_state=None, clock=time.monotonic,
                 wall=server_save_time, sleep=time.sleep, fill_login=None, close_dialog=None, client=None):
        if game_state is None:
            from src.incidents import game_state
        self.press, self.logout, self.log, self.incident = press, logout, log, incident
        self.game_state, self.clock, self.wall, self.sleep = game_state, clock, wall, sleep
        if fill_login is None:
            from src.login_screen import fill_password as fill_login
        self.fill_login = fill_login
        if close_dialog is None:
            from src.login_screen import close_dialog
        self.close_dialog = close_dialog
        self.client = client       # None: Tibia is never restarted (only the app gives one)
        self.out_since = None      # out of the game when it should not be: since then
        self.tries_since = None    # trying to log back in: since then, or since the last restart
        self.restarts = 0
        self._restart = None       # while restarting: {'step', 'at', 'pid'}
        self.restarted_at = float('-inf')
        self._login_asked = None   # you asked to log in: since then
        self._slow_reported = False
        self._no_password_reported = None
        self.in_game = True        # until a check says otherwise
        self.status = 'Logs out at 09:55, back in at 10:15 (Berlin time)'
        self.break_day = None      # the date of the server save being sat out
        self._next_check = self.next_logout = self.next_keepalive = self.next_enter = 0
        self.attempts = 0
        self._focus_warned_at = None
        self._gave_up_day = None
        self._seen_in_game = False
        self.reconnect_since = None
        self._dismiss_at = []

    def _focused(self, context, now, doing):
        if context is not None and context.focused:
            return True
        if self._focus_warned_at is None or now - self._focus_warned_at >= 300:
            self._focus_warned_at = now
            self.log(f'Server save: bring Tibia to the front so MiniBot can {doing}')
            self.incident(f'Server save: cannot {doing}, Tibia is not the front app', 'relog_no_focus')
        self.status = f'Server save: waiting for Tibia to be in front to {doing}'
        return False

    def step(self, values, context, now=None):
        """Returns 'logout', 'keepalive', 'pressed', 'back' (in game again) or None."""
        now = self.clock() if now is None else now
        if now < self._next_check:
            return None
        self._next_check = now + CHECK_SECONDS
        state = self.game_state()
        was_in_game = self._seen_in_game and self.in_game
        self.in_game = state is None or state['in_game']   # no window: nothing to protect, nothing to press
        if state is not None and state['in_game']:
            self._seen_in_game = True
        wall = self.wall()
        today, current = wall.date(), phase(wall)
        if self._restart:                  # also with Reconnect off: you may have asked for it
            self.in_game = False
            result = self._restarting(now)
            self._follow_out(state, current, today, now)
            return result
        if self._login_asked is not None:
            result = self._asked_login(state, context, now)
            if result:
                self._follow_out(state, current, today, now)
                return result
        if not values.get('relog_enabled'):
            self.break_day = self.reconnect_since = self._restart = None
            self._dismiss_at = []
            self._follow_out(state, current, today, now)
            return None
        result = self._step(state, context, now, was_in_game, today, current)
        self._follow_out(state, current, today, now)
        return result

    def _follow_out(self, state, current, today, now):
        """Since when the character is out of the game while it should be in: not while server save keeps it out."""
        if self._restart is None and state is not None and state['in_game']:
            self.out_since = self.tries_since = None
            self.restarts = 0
        elif current == 'break' and self.break_day == today:
            self.out_since = None
        elif self.out_since is None:
            self.out_since = now

    def _step(self, state, context, now, was_in_game, today, current):
        if self._dismiss_at and self.in_game and now >= self._dismiss_at[0]:
            if context is not None and context.focused:
                self._dismiss_at.pop(0)
                self.press('escape')
                if not self._dismiss_at:
                    self.log('Back in game: pressed Escape to close login pop-ups')
                return 'dismiss'

        server_save = current == 'break' or (current == 'login' and self.break_day == today)
        if server_save:
            self.reconnect_since = None
        elif state is not None:
            if was_in_game and not state['in_game'] and self.reconnect_since is None:
                self.reconnect_since, self.attempts, self._slow_reported = now, 0, False
                self.tries_since, self.restarts = None, 0
                self.next_enter = now + RECONNECT_DELAY
                self.log(f"Disconnected (window {state['title']!r}): logging back in in {RECONNECT_DELAY} s")
            if self.reconnect_since is not None:
                return self._reconnect(state, context, now)

        if current == 'break':
            if self.break_day != today:
                self.break_day, self.attempts = today, 0
                self.tries_since, self.restarts = None, 0
                self.log('Server save: logging out at 09:55, back in at 10:15')
            if state is None:
                self.status = 'Server save break: Tibia window gone'
                return None
            if state['in_game']:
                if now < self.next_logout or not self._focused(context, now, 'log out'):
                    return None
                self.next_logout = now + LOGOUT_RETRY_SECONDS
                left = self.logout()
                self.in_game = not left
                self.log('Server save: logged out until 10:15' if left else
                         'Server save: logout refused (in a fight?); trying again in 30 s')
                if not left:
                    self.incident('Server save logout did not leave the game', 'relog_logout_failed')
                self.status = 'Server save break: logged out until 10:15'
                return 'logout'
            self.status = 'Server save break: logged out until 10:15'
            return self._keepalive(context, now)

        if current == 'login' and self.break_day == today and state is not None:
            if state['in_game']:
                self.log(f'Server save: back in game ({self.attempts} Enter press(es))')
                self._dismiss_at = [now + delay for delay in DISMISS_AFTER]
                self.break_day = None
                self.status = 'Back in game after server save'
                return 'back'
            return self._login_attempt(state, context, now, 'Server save')

        if current == 'play' and self.break_day == today and not self.in_game and self._gave_up_day != today:
            self._gave_up_day = today
            self.log('Server save: still not in game at 12:15; giving up')
            self.incident(f'Could not log back in after server save ({self.attempts} Enter presses)',
                          'relog_gave_up')
        if current == 'play':
            self.status = 'Logs out at 09:55, back in at 10:15 (Berlin time)'
        return None

    def _reconnect(self, state, context, now):
        if state['in_game']:
            self.log(f'Reconnected: back in game ({self.attempts} Enter press(es))')
            self._dismiss_at = [now + delay for delay in DISMISS_AFTER]
            self.reconnect_since = None
            self.status = 'Back in game after a disconnect'
            return 'back'
        if now - self.reconnect_since >= RECONNECT_SLOW_AFTER and not self._slow_reported:
            self._slow_reported = True
            self.log('Disconnected: still not in game after 30 min; trying every 10 min from now on')
            self.incident(f'Still disconnected after 30 min ({self.attempts} Enter presses); still trying',
                          'reconnect_slow')
        if now < self.next_enter:
            self.status = 'Disconnected: logging back in shortly'
            return self._keepalive(context, now)
        result = self._login_attempt(state, context, now, 'Reconnect')
        if result == 'pressed' and self._slow_reported:
            self.next_enter = now + RECONNECT_SLOW_SECONDS
        return result

    def _login_attempt(self, state, context, now, label):
        """Fill the password if the login screen shows, then Enter; keepalive between tries."""
        if now < self.next_enter or not self._focused(context, now, 'log back in'):
            return self._keepalive(context, now)
        today = self.wall().date()
        if self.tries_since is None:
            self.tries_since = now
        wait = RESTART_AFTER if self.restarts == 0 else RESTART_EVERY
        if self.client is not None and self.restarts < MOST_RESTARTS and now - self.tries_since >= wait:
            return self._begin_restart(state, now, label)
        try:
            if self.close_dialog():
                self.log(f'{label}: clicked Ok on a message box')
                self.sleep(1)
        except Exception as exc:
            self.log(f'{label}: could not check for a message box ({exc!r})')
        try:
            filled = self.fill_login(state['pid'])
        except Exception as exc:
            filled = f'could not fill ({exc!r})'
        if filled != 'not login screen':
            self.log(f'{label}: login screen, password: {filled}')
        if filled == 'no password saved' and self._no_password_reported != today:
            self._no_password_reported = today
            self.incident(f'{label}: login screen needs the password, and none is saved in the Keychain',
                          'relog_no_password')
        if filled == 'filled':
            self.sleep(0.3)
        self.press('enter')
        self.attempts += 1
        self.next_enter = now + (QUICK_SECONDS if self.attempts < QUICK_ATTEMPTS else SLOW_SECONDS)
        self.status = f'{label}: logging back in (Enter press {self.attempts})'
        self.log(f"{label}: pressed Enter to log back in (attempt {self.attempts}, window {state['title']!r})")
        if self.attempts == 6:
            self.incident(f'{label}: still not in game after 6 Enter presses', 'relog_slow')
        return 'pressed'

    # --- what you ask for on the page

    def why_not(self, restart=False):
        """Why it can't be done now, or None. Asked on the page's thread, so it only looks."""
        state = self.game_state()
        if restart and self.client is None:
            return 'Restarting Tibia needs macOS'
        if self._restart:
            return 'Tibia is restarting'
        if state is not None and state['in_game']:
            return 'The character is in the game' + (': Tibia stays open' if restart else '')
        if state is None and not restart:
            return 'Tibia is not open'
        return None

    def log_in_now(self, now):
        """Fill in the password and press Enter at the next chance, Reconnect on or off."""
        if self.why_not():
            return
        self._login_asked, self.next_enter = now, now
        self.log('You asked to log in now')
        if self.client is not None:
            self.client.to_front()

    def _asked_login(self, state, context, now):
        if state is None or state['in_game'] or now - self._login_asked > ASKED_SECONDS:
            self._login_asked = None
            return None
        result = self._login_attempt(state, context, now, 'You asked')
        if result == 'pressed':
            self._login_asked = None
        return result or 'waiting'

    def restart_now(self, now):
        """Quit Tibia and open its launcher; only out of the game."""
        if self.why_not(restart=True):
            return
        state = self.game_state()
        if state is None:                   # not open at all: only the launcher
            self.log('You asked to restart Tibia: it is not open, so opening its launcher')
            self.client.open_launcher()
            self._restart = {'step': 'open', 'at': now, 'pid': None, 'label': 'You asked', 'asked': True}
        else:
            self._begin_restart(state, now, 'You asked', 'You asked to restart Tibia', asked=True)
        self.in_game = False

    def _begin_restart(self, state, now, label, why=None, asked=False):
        minutes = round((now - self.tries_since) / 60) if self.tries_since is not None else 0
        if why is None:
            why = f'{label}: not back in game after {minutes} min of tries'
            self.incident(f'{label}: not back in game after {minutes} min; restarting Tibia', 'client_restart')
        self.log(f'{why}; restarting Tibia through its launcher, which installs an update first')
        self.client.quit(state['pid'])
        self._restart = {'step': 'quit', 'at': now, 'pid': state['pid'], 'label': label, 'asked': asked}
        self.in_game = False
        self.status = f'{label}: restarting Tibia'
        return 'restart'

    def _restarting(self, now):
        """Quit, open the launcher, wait for the new client: a step at a time, nothing waits here."""
        restart, label = self._restart, self._restart['label']
        if restart['step'] == 'quit':
            if self.client.gone(restart['pid']):
                self.client.open_launcher()
                self.log(f'{label}: Tibia quit; opened its launcher')
                restart.update(step='open', at=now)
            elif now - restart['at'] >= QUIT_SECONDS and not restart.get('forced'):
                restart['forced'] = True
                self.log(f'{label}: Tibia did not quit; making it quit')
                self.client.quit(restart['pid'], force=True)
            elif now - restart['at'] >= QUIT_SECONDS * 2:
                return self._restarted(now, f'{label}: Tibia did not quit, not even when made to', 'client_restart_failed')
            return 'restarting'
        state = self.game_state()
        if state is not None and state['pid'] != restart['pid']:
            self.log(f'{label}: Tibia is open again; logging in')
            try:
                self.client.to_front()
            except Exception as exc:
                self.log(f'{label}: could not bring Tibia to the front ({exc!r})')
            return self._restarted(now)
        if now - restart['at'] >= LAUNCH_SECONDS:
            return self._restarted(now, f'{label}: Tibia did not open again within {LAUNCH_SECONDS // 60} min of '
                                        'starting its launcher', 'client_restart_failed')
        return 'restarting'

    def _restarted(self, now, problem=None, kind=None):
        asked = self._restart.get('asked')
        self._restart, self.tries_since = None, now
        self.restarts += 0 if asked else 1          # yours don't use up the bot's own
        self.restarted_at = now
        self.next_enter = now + 5           # the client needs a moment for its login screen
        if problem:
            self.log(problem)
            self.incident(problem, kind)
        self.status = 'Restarted Tibia; logging back in'
        return 'restarted'

    @property
    def restarting(self):
        """Restarting Tibia, or just did: a new client is no surprise."""
        return self._restart is not None or self.clock() - self.restarted_at < 60

    def _keepalive(self, context, now):
        """Down then Up: input for the character list, selection back on the top row."""
        if now < self.next_keepalive or context is None or not context.focused:
            return None
        self.next_keepalive = now + KEEPALIVE_SECONDS
        self.press('down')
        self.sleep(0.2)
        self.press('up')
        return 'keepalive'

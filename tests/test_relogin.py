"""Server save on a schedule: out at 09:55, Down/Up until 10:15, Enter until back in game."""

from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.relogin import SERVER_SAVE_ZONE, Relogger, phase

IN_GAME = {'pid': 1, 'title': 'Tibia - Knight', 'in_game': True}
LIST = {'pid': 1, 'title': 'Tibia', 'in_game': False}
FRONT = SimpleNamespace(focused=True)
AWAY = SimpleNamespace(focused=False)
ON = {'relog_enabled': True}


def at(hour, minute, second=0):
    return datetime(2026, 12, 3, hour, minute, second, tzinfo=SERVER_SAVE_ZONE)


@pytest.mark.parametrize('when, expected', [
    (at(9, 54, 59), 'play'), (at(9, 55), 'break'), (at(10, 14, 59), 'break'),
    (at(10, 15), 'login'), (at(12, 14), 'login'), (at(12, 15), 'play'), (at(22, 0), 'play'),
])
def test_phases(when, expected):
    assert phase(when) == expected


class Game:
    """A fake Tibia: logout leaves the game, Enter on the list enters it."""

    def __init__(self, start, enter_works_after=None):
        self.state = dict(IN_GAME)
        self.outdated = False           # Enter does nothing until Tibia is restarted (2026-12-15)
        self.quits, self.opens, self.launch_seconds = True, 0, 20
        self.opened_at = None
        self.clock = [0.0]
        self.start = start
        self.enter_works_after = enter_works_after
        self.keys = []

    def wall(self):
        return self.start + timedelta(seconds=self.clock[0])

    def press(self, key):
        self.keys.append(key)
        if self.state is None:
            return
        if key == 'enter' and not self.outdated and (self.enter_works_after is None or self.wall() >= self.enter_works_after):
            self.state = {**IN_GAME, 'pid': self.state['pid']}

    # --- the app, for a restart
    def quit(self, pid, force=False):
        self.keys.append('force quit' if force else 'quit')
        if self.quits or force and self.quits is None:
            self.state = None

    def gone(self, pid):
        return self.state is None

    def open_launcher(self):
        self.opens += 1
        self.opened_at = self.clock[0]

    def to_front(self):
        self.keys.append('to front')

    def tick(self):
        if self.opened_at is not None and self.clock[0] - self.opened_at >= self.launch_seconds:
            self.opened_at, self.outdated = None, False         # the launcher installed the update
            self.state = {**LIST, 'pid': 100 + self.opens}

    def logout(self):
        self.keys.append('cmd+l')
        self.state = dict(LIST)
        return True

    def relogger(self):
        return Relogger(self.press, self.logout, Mock(), Mock(), game_state=lambda: self.state,
                        clock=lambda: self.clock[0], wall=self.wall, sleep=lambda s: None,
                        fill_login=lambda pid: 'not login screen', close_dialog=lambda: False, client=self)

    def run(self, relogger, until, context=FRONT, values=ON, step=2):
        results = []
        while self.wall() < until:
            self.tick()
            results.append(relogger.step(values, context, self.clock[0]))
            self.clock[0] += step
        return results


def test_logs_out_at_0955_keeps_the_list_alive_and_is_back_after_1015():
    game = Game(at(9, 50))
    relogger = game.relogger()
    game.run(relogger, at(9, 55))
    assert game.keys == []
    game.run(relogger, at(10, 15))
    assert game.keys[0] == 'cmd+l' and game.keys.count('cmd+l') == 1
    middle = game.keys[1:]
    assert set(middle) == {'down', 'up'} and middle[:2] == ['down', 'up']
    assert 115 <= middle.count('down') <= 121          # every 10 s for 20 min
    assert not relogger.in_game
    results = game.run(relogger, at(10, 16))
    assert 'pressed' in results and 'back' in results
    assert game.keys.count('enter') == 1 and relogger.in_game
    game.run(relogger, at(10, 17))
    assert game.keys.count('escape') == 4             # login pop-ups (Anniversary Calendar) closed
    before = len(game.keys)
    game.run(relogger, at(11, 0))
    assert len(game.keys) == before                   # nothing more once back


def test_world_still_down_retries_enter_with_keepalive_between():
    game = Game(at(9, 54), enter_works_after=at(10, 25))
    relogger = game.relogger()
    game.run(relogger, at(10, 30))
    enters = game.keys.count('enter')
    assert 10 <= enters <= 32
    assert game.state['in_game'] and relogger.in_game
    after = game.keys[game.keys.index('enter'):]
    assert 'down' in after                            # list kept alive between tries


def test_kicked_before_0955_still_comes_back():
    game = Game(at(9, 50))
    relogger = game.relogger()
    game.state = dict(LIST)                           # kicked early: no logout keys needed
    game.run(relogger, at(10, 16))
    assert 'cmd+l' not in game.keys and game.state['in_game']


def test_disabled_does_nothing():
    game = Game(at(9, 54))
    relogger = game.relogger()
    game.run(relogger, at(10, 30), values={'relog_enabled': False})
    assert game.keys == [] and game.state['in_game']


def test_starting_on_the_character_list_is_left_alone():
    game = Game(at(14, 0))
    relogger = game.relogger()
    game.state = dict(LIST)
    game.run(relogger, at(15, 0))
    assert game.keys == [] and not relogger.in_game


def test_connection_lost_while_playing_logs_back_in_after_30_s():
    """2026-12-04 10:32: the server closed the connection 16 min after server save."""
    game = Game(at(10, 30))
    relogger = game.relogger()
    filled = []
    relogger.fill_login = lambda pid: filled.append(pid) or 'filled'
    game.run(relogger, at(10, 32))
    assert game.keys == []
    game.state = dict(LIST)
    game.run(relogger, at(10, 32, 28))
    assert 'enter' not in game.keys                   # waits 30 s first
    results = game.run(relogger, at(10, 33))
    assert 'pressed' in results and 'back' in results and relogger.in_game
    assert game.keys.count('enter') == 1 and filled == [1]
    game.run(relogger, at(10, 34))
    assert game.keys[-4:] == ['escape'] * 4
    before = len(game.keys)
    game.run(relogger, at(11, 0))
    assert len(game.keys) == before


def test_reconnect_needs_the_feature_and_tibia_in_front():
    game = Game(at(14, 0))
    relogger = game.relogger()
    game.run(relogger, at(14, 1))
    game.state = dict(LIST)
    game.run(relogger, at(14, 5), values={'relog_enabled': False})
    game.run(relogger, at(14, 10), context=AWAY)
    assert game.keys == []


def test_reconnect_keeps_trying_every_10_min_after_a_long_outage():
    """2026-12-12 00:02: it gave up after 30 min and the character stayed out until morning."""
    game = Game(at(14, 0), enter_works_after=at(19, 0))
    relogger = game.relogger()
    game.run(relogger, at(14, 1))
    game.state = dict(LIST)
    game.run(relogger, at(15, 0), step=5)
    kinds = [call.args[1] for call in relogger.incident.call_args_list]
    assert kinds == ['relog_slow', 'client_restart', 'client_restart', 'reconnect_slow', 'client_restart']
    assert game.opens == 3                  # and no more: Tibia is not what keeps it out
    presses = game.keys.count('enter')
    game.run(relogger, at(16, 0), step=5)
    assert 5 <= game.keys.count('enter') - presses <= 7
    game.run(relogger, at(19, 11), step=5)
    assert relogger.in_game and game.state['in_game']


def test_connection_lost_box_is_closed_before_enter():
    """2026-12-11: Enter does not press its Ok, 23 tries went nowhere."""
    game = Game(at(14, 0))
    relogger = game.relogger()
    box = [True]
    enter = relogger.press
    relogger.press = lambda key: None if key == 'enter' and box[0] else enter(key)
    relogger.close_dialog = lambda: box[0] and not box.clear() and not box.append(False)
    game.run(relogger, at(14, 1))
    game.state = dict(LIST)
    game.run(relogger, at(14, 2))
    assert relogger.in_game and game.keys.count('enter') == 1


def test_a_failed_box_check_does_not_stop_the_login():
    game = Game(at(14, 0))
    relogger = game.relogger()
    relogger.close_dialog = Mock(side_effect=RuntimeError('no capture'))
    game.run(relogger, at(14, 1))
    game.state = dict(LIST)
    game.run(relogger, at(14, 2))
    assert relogger.in_game


def test_finds_the_ok_of_a_message_box_but_not_of_the_character_list():
    import numpy as np
    from PIL import Image
    from src import login_screen
    box = np.asarray(Image.open('tests/fixtures/connection_lost.png').convert('RGB'))
    clicks = []
    assert login_screen.close_dialog(lambda: box, lambda x, y: clicks.append((x, y)))
    x, y = clicks[0]
    assert abs(x - 293.5) <= 1 and abs(y - 148.5) <= 1
    with_list = box.copy()
    title = np.asarray(Image.open('src/data/select_character_title.png').convert('RGB'))
    with_list[5:5 + title.shape[0], 5:5 + title.shape[1]] = title
    assert not login_screen.close_dialog(lambda: with_list, lambda x, y: clicks.append((x, y)))
    assert not login_screen.close_dialog(lambda: np.zeros((300, 300, 3), np.uint8), None)
    assert len(clicks) == 1


def test_no_keys_while_tibia_is_not_in_front():
    game = Game(at(9, 54))
    relogger = game.relogger()
    game.run(relogger, at(10, 20), context=AWAY)
    assert game.keys == []
    kinds = {call.args[1] for call in relogger.incident.call_args_list}
    assert kinds == {'relog_no_focus'}


def test_failed_logout_is_retried_and_reported():
    game = Game(at(9, 54, 50))
    relogger = game.relogger()
    relogger.logout = Mock(return_value=False)
    game.run(relogger, at(9, 56, 10))
    assert relogger.logout.call_count == 3            # 09:55:00, :30, 09:56:00
    assert relogger.incident.call_args_list[0].args[1] == 'relog_logout_failed'


def test_gives_up_at_1215():
    game = Game(at(9, 54), enter_works_after=at(23, 0))
    relogger = game.relogger()
    game.run(relogger, at(12, 20), step=5)
    kinds = [call.args[1] for call in relogger.incident.call_args_list]
    assert kinds == ['relog_slow', 'client_restart', 'client_restart', 'client_restart', 'relog_gave_up']
    presses = len(game.keys)
    game.run(relogger, at(13, 0), step=5)
    assert len(game.keys) == presses


def test_login_screen_gets_the_password_before_enter():
    game = Game(at(10, 14))
    game.state = dict(LIST)
    relogger = game.relogger()
    filled = []
    relogger.fill_login = lambda pid: filled.append(pid) or 'filled'
    game.run(relogger, at(10, 16))
    assert filled == [1] and game.keys.count('enter') == 1 and relogger.in_game


def test_missing_password_is_reported_once_per_day():
    game = Game(at(10, 14), enter_works_after=at(23, 0))
    game.state = dict(LIST)
    relogger = game.relogger()
    relogger.fill_login = lambda pid: 'no password saved'
    game.run(relogger, at(10, 30))
    kinds = [call.args[1] for call in relogger.incident.call_args_list]
    assert kinds.count('relog_no_password') == 1


def test_fill_password_needs_the_two_field_login_screen():
    from src.login_screen import fill_password
    assert fill_password(1, read=lambda: 'x', fields=lambda pid: []) == 'not login screen'
    assert fill_password(1, read=lambda: None, fields=lambda pid: ['email', 'password']) == 'no password saved'


def test_read_password_from_keychain():
    from types import SimpleNamespace as NS
    from src.login_screen import read_password
    assert read_password(run=lambda *a, **k: NS(returncode=0, stdout='secret\n')) == 'secret'
    assert read_password(run=lambda *a, **k: NS(returncode=44, stdout='')) is None


def test_escapes_wait_for_tibia_in_front():
    game = Game(at(10, 14))
    game.state = dict(LIST)
    relogger = game.relogger()
    game.run(relogger, at(10, 15, 4))
    assert relogger.in_game and 'escape' not in game.keys
    game.run(relogger, at(10, 17), context=AWAY)
    assert 'escape' not in game.keys
    game.run(relogger, at(10, 18))
    assert game.keys.count('escape') == 4


# --- restarting Tibia

def test_an_outdated_client_is_restarted_and_logs_in():
    """2026-12-15: an update came with the server save; the old client never got back in."""
    game = Game(at(9, 54))
    game.outdated = True
    relogger = game.relogger()
    results = game.run(relogger, at(10, 20, 30))
    assert 'restart' in results and game.keys.count('quit') == 1 and game.opens == 1
    game.run(relogger, at(10, 22))
    assert relogger.in_game and game.state['pid'] == 101
    assert [call.args[1] for call in relogger.incident.call_args_list] == ['relog_slow', 'client_restart']
    assert 'to front' in game.keys and relogger.restarts == 0 and relogger.out_since is None


def test_nothing_is_pressed_while_tibia_restarts():
    game = Game(at(9, 54))
    game.outdated, game.launch_seconds = True, 60
    relogger = game.relogger()
    game.run(relogger, at(10, 20, 2))
    assert game.state is None
    keys = len(game.keys)
    results = game.run(relogger, at(10, 21))
    assert not relogger.in_game and set(results) == {'restarting'} and len(game.keys) == keys


def test_a_client_that_does_not_quit_is_made_to():
    game = Game(at(14, 0), enter_works_after=at(23, 0))
    game.quits = None                       # only when made to
    relogger = game.relogger()
    game.run(relogger, at(14, 1))
    game.state = dict(LIST)
    game.run(relogger, at(14, 7))
    assert game.keys.count('force quit') == 1 and game.opens == 1


def test_a_client_that_never_quits_is_left_alone():
    game = Game(at(14, 0), enter_works_after=at(23, 0))
    game.quits = False
    relogger = game.relogger()
    game.run(relogger, at(14, 1))
    game.state = dict(LIST)
    game.run(relogger, at(14, 8))
    assert game.opens == 0 and 'client_restart_failed' in [call.args[1] for call in relogger.incident.call_args_list]
    assert game.keys[-1] in ('enter', 'down', 'up')            # it goes on trying the usual way


def test_a_launcher_that_starts_nothing():
    game = Game(at(14, 0), enter_works_after=at(23, 0))
    game.launch_seconds = 10 ** 6
    relogger = game.relogger()
    game.run(relogger, at(14, 1))
    game.state = dict(LIST)
    game.run(relogger, at(14, 12))
    problems = [call.args[0] for call in relogger.incident.call_args_list if call.args[1] == 'client_restart_failed']
    assert problems == ['Reconnect: Tibia did not open again within 3 min of starting its launcher']
    assert not relogger.restarting or relogger.clock() - relogger.restarted_at < 60


def test_out_of_the_game_counts_only_when_it_should_be_in():
    game = Game(at(9, 50), enter_works_after=at(10, 30))
    relogger = game.relogger()
    game.run(relogger, at(10, 14))
    assert not relogger.in_game and relogger.out_since is None          # server save: as planned
    game.run(relogger, at(10, 16))
    assert relogger.out_since == pytest.approx(25 * 60, abs=3)
    game.run(relogger, at(10, 32))
    assert relogger.in_game and relogger.out_since is None
    game.state, game.enter_works_after = dict(LIST), at(23, 0)      # a disconnect, and it stays out
    game.run(relogger, at(10, 33))
    assert relogger.out_since == pytest.approx(42 * 60, abs=3)


def test_out_of_the_game_counts_with_reconnect_off_too():
    game = Game(at(14, 0))
    relogger = game.relogger()
    game.run(relogger, at(14, 1), values={})
    game.state = dict(LIST)
    game.run(relogger, at(14, 5), values={})
    assert relogger.out_since == pytest.approx(60, abs=3) and game.keys == []


def test_without_a_client_tibia_is_never_restarted():
    """Only the app gives one: on 2026-12-15 a simulation opened the launcher next to a game."""
    game = Game(at(9, 54))
    game.outdated = True
    relogger = Relogger(game.press, game.logout, Mock(), Mock(), game_state=lambda: game.state,
                        clock=lambda: game.clock[0], wall=game.wall, sleep=lambda s: None,
                        fill_login=lambda pid: 'not login screen', close_dialog=lambda: False)
    game.run(relogger, at(11, 0))
    assert game.opens == 0 and 'quit' not in game.keys


# --- what you ask for on the page

def test_log_in_now_works_with_reconnect_off_and_only_out_of_the_game():
    game = Game(at(14, 0))
    relogger = game.relogger()
    assert relogger.why_not() == 'The character is in the game'
    game.state = dict(LIST)
    game.run(relogger, at(14, 1), values={})
    assert relogger.why_not() is None and 'enter' not in game.keys
    relogger.log_in_now(game.clock[0])
    game.run(relogger, at(14, 1, 10), values={})
    assert game.keys.count('enter') == 1 and relogger.in_game and 'to front' in game.keys


def test_log_in_now_gives_up_without_tibia_in_front():
    game = Game(at(14, 0))
    relogger = game.relogger()
    game.state = dict(LIST)
    relogger.log_in_now(game.clock[0])
    game.run(relogger, at(14, 1), context=AWAY, values={})
    assert 'enter' not in game.keys and relogger._login_asked is None


def test_restart_now_only_out_of_the_game_and_it_uses_up_none_of_the_bots_own():
    game = Game(at(14, 0), enter_works_after=at(23, 0))
    relogger = game.relogger()
    assert relogger.why_not(restart=True) == 'The character is in the game: Tibia stays open'
    relogger.restart_now(game.clock[0])
    assert game.opens == 0
    game.state = dict(LIST)
    game.run(relogger, at(14, 1), values={})
    relogger.restart_now(game.clock[0])
    assert relogger.why_not(restart=True) == 'Tibia is restarting'
    game.run(relogger, at(14, 2), values={})
    assert game.keys.count('quit') == 1 and game.opens == 1 and game.state['pid'] == 101
    assert relogger.restarts == 0 and relogger.incident.call_count == 0


def test_restart_now_opens_tibia_when_it_is_closed():
    game = Game(at(14, 0))
    relogger = game.relogger()
    game.state = None
    relogger.restart_now(game.clock[0])
    game.run(relogger, at(14, 1), values={})
    assert game.opens == 1 and game.state['pid'] == 101 and 'quit' not in game.keys


def test_nothing_to_restart_with_without_a_client():
    game = Game(at(14, 0))
    relogger = Relogger(game.press, game.logout, Mock(), Mock(), game_state=lambda: game.state,
                        clock=lambda: game.clock[0], wall=game.wall, sleep=lambda s: None)
    game.state = dict(LIST)
    assert relogger.why_not(restart=True) == 'Restarting Tibia needs macOS'

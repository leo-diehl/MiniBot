"""Clicking, pressing and typing in the game from the page."""

import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pyautogui
import pytest

from src import game_mouse
from src.managers.bot_runner import CONTROL_SECONDS
from src.web_server import Refused
from src.window_capture import GameWindow, covering, windows_over
from tests.fake_bot import FakeObserver
from tests.test_app import world                # noqa: F401  (a fixture)
from tests.test_bot_runner import session       # noqa: F401
from tests.test_game_keyboard import keyboard   # noqa: F401


# --- from the page

def test_clicks_and_keys_reach_the_game_with_what_is_held(world):
    s = world
    assert s.tell('control', do='click', x=0.5, y=0.25, button='left') == {}
    s.tell('control', do='click', x=0.5, y=0.25, button='right', held=['command'])
    s.tell('control', do='key', key='up')
    s.tell('control', do='key', key='left', held=['command'])
    assert s.game.clicks == [(500, 175, 'left', []), (500, 175, 'right', ['command'])]
    assert s.game.pressed == ['up', 'command+left']


@pytest.mark.parametrize('body', [
    {}, {'do': 'key', 'key': 'q'}, {'do': 'key', 'key': 'escape', 'held': ['command']}, {'do': 'key', 'key': 'up', 'held': ['ctrl']},
    {'do': 'click', 'x': 1.2, 'y': 0, 'button': 'left'}, {'do': 'click', 'x': float('nan'), 'y': 0, 'button': 'left'},
    {'do': 'click', 'x': True, 'y': 0, 'button': 'left'}, {'do': 'click', 'x': 0, 'y': 0, 'button': 'middle'},
    {'do': 'text', 'text': 5}])
def test_anything_else_is_refused(world, body):
    with pytest.raises(Refused):
        world.tell('control', **body)
    assert not world.game.clicks and not world.game.pressed


def test_tibia_comes_to_the_front_first(world):
    s = world
    s.game.focused = False
    s.bridge.remote.to_front = lambda: setattr(s.game, 'focused', True)
    s.tell('control', do='key', key='up')
    assert s.game.pressed == ['up']


def test_nothing_is_sent_when_tibia_does_not_come_to_the_front(world, monkeypatch):
    monkeypatch.setattr('src.remote_control.FRONT_SECONDS', 0.1)
    world.game.focused = False
    with pytest.raises(Refused, match='front'):
        world.tell('control', do='key', key='up')
    assert not world.game.pressed and not world.app.input_lock.locked()


def test_text_goes_only_into_a_text_field_and_not_into_the_log(world, monkeypatch, tmp_path):
    s = world
    s.tell('control', do='text', text='hello ‘there’')
    assert s.game.draft == "hello 'there'"
    assert 'hello' not in (tmp_path / 'session.log').read_text()
    with pytest.raises(Refused, match='Too long'):
        s.tell('control', do='text', text='x' * 201)
    real = FakeObserver.poll

    def elsewhere(observer, **more):
        return SimpleNamespace(**{**real(observer).__dict__, 'chat_ready': False, 'text_field': False, **more})
    monkeypatch.setattr(FakeObserver, 'poll', elsewhere)
    with pytest.raises(Refused, match='text field'):
        s.tell('control', do='text', text='q')
    monkeypatch.setattr(FakeObserver, 'poll', lambda observer: elsewhere(observer, text_field=True))
    s.game.draft = ''
    s.tell('control', do='text', text='in  another field ')
    assert s.game.draft == 'in  another field '


def test_it_waits_for_the_bot_to_finish_and_gives_up(world, monkeypatch):
    s = world
    monkeypatch.setattr('src.remote_control.BUSY_SECONDS', 0.1)
    with s.app.input_lock:
        with pytest.raises(Refused, match='in the middle'):
            s.tell('control', do='key', key='up')
    monkeypatch.setattr('src.remote_control.BUSY_SECONDS', 3)
    s.app.input_lock.acquire()
    threading.Timer(0.2, s.app.input_lock.release).start()
    s.tell('control', do='key', key='up')
    assert s.game.pressed == ['up']


def test_not_during_a_test_that_uses_the_mouse(world):
    world.app.screen.test = {'done': False}
    with pytest.raises(Refused, match='test'):
        world.tell('control', do='key', key='up')


def test_the_pointer_in_a_corner_stops_it(world):
    world.app.feature_manager.click_window = Mock(side_effect=pyautogui.FailSafeException)
    with pytest.raises(Refused, match='corner'):
        world.tell('control', do='click', x=0, y=0, button='left')


def test_a_running_bot_stands_still_and_says_so(world):
    s = world
    s.game.mana = 100
    s.tell('start')
    s.run(until=lambda: s.app.runner and s.app.runner.mana.value)
    s.tell('control', do='key', key='up')
    s.game.mana = 2000
    s.run(0.8)
    assert 'f11' not in s.game.pressed
    assert s.bridge.state()['session']['wait'] == 'Waiting while you control the game'
    assert 'You control the game from the page: the bot waits' in [e['text'] for e in s.bridge.state()['session']['events']]
    s.app.runner.controlled_until = time.monotonic()
    s.run(until=lambda: 'f11' in s.game.pressed)


# --- the bot meanwhile

def test_the_bot_goes_on_some_seconds_after_the_last_input(session):
    s = session
    s.values['food_enabled'] = True
    s.runner.hands_on()
    s.clock[0] += CONTROL_SECONDS - 1
    s.runner.hands_on()
    s.clock[0] += CONTROL_SECONDS - 1
    s.runner.tick()
    assert not s.events
    s.clock[0] += 1
    s.runner.tick()
    assert s.events == ['food']


def test_the_session_still_ends_on_time_while_you_control_it(session):
    s = session
    s.values.update(timer_enabled=True, logout_timer_minutes=2)
    s.runner.tick()
    s.clock[0] += 130
    s.runner.hands_on()
    s.runner.tick()
    assert s.stop.is_set()
    s.features.timed_logout.assert_called_once()


# --- the events

class Mouse:
    kCGHIDEventTap, kCGMouseButtonLeft, kCGMouseButtonRight, kCGMouseEventClickState = 0, 'L', 'R', 'state'
    kCGEventMouseMoved, kCGEventLeftMouseDown, kCGEventLeftMouseUp = 'move', 'left down', 'left up'
    kCGEventRightMouseDown, kCGEventRightMouseUp = 'right down', 'right up'

    def __init__(self, log):
        self.log = log

    def CGEventCreateMouseEvent(self, source, kind, point, button):
        return {'kind': kind, 'point': point}

    def CGEventSetIntegerValueField(self, event, field, value):
        event[field] = value

    def CGEventSetFlags(self, event, flags):
        event['flags'] = flags

    def CGEventPost(self, tap, event):
        self.log.append((event['kind'], event['flags']))


def click(log, sleep=lambda seconds: None, **how):
    controls = SimpleNamespace(keyDown=lambda key: log.append(f'{key} down'), keyUp=lambda key: log.append(f'{key} up'), flags=lambda: 7)
    game_mouse.click((10, 20), controls=controls, native=Mouse(log), sleep=sleep, **how)


def test_a_click_holds_its_keys_around_it(monkeypatch):
    monkeypatch.setattr('src.game_mouse.pyautogui.failSafeCheck', lambda: None)
    log = []
    click(log)
    assert log == [('move', 0), ('left down', 0), ('left up', 0)]
    log.clear()
    click(log, button='right', held=['command'])
    assert log == ['command down', ('move', 7), ('right down', 7), ('right up', 7), 'command up']


def test_an_interrupted_click_releases_everything(monkeypatch):
    monkeypatch.setattr('src.game_mouse.pyautogui.failSafeCheck', lambda: None)
    log = []

    def sleep(seconds):
        if ('left down', 7) in log:
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        click(log, sleep, held=['command'])
    assert log[-2:] == [('left up', 7), 'command up']


def test_a_held_arrow_has_the_flags_of_command(keyboard):
    board, native = keyboard
    board.hotkey('command', 'left')
    assert native.posted[1]['flags'] & native.kCGEventFlagMaskCommand
    assert not native.posted[-1]['down'] and not board.held


# --- windows on the Mac

def window(number, owner, x, y, w, h, layer=0, alpha=1):
    return {'kCGWindowNumber': number, 'kCGWindowOwnerName': owner, 'kCGWindowLayer': layer, 'kCGWindowAlpha': alpha,
            'kCGWindowBounds': {'X': x, 'Y': y, 'Width': w, 'Height': h}}


WINDOWS = [window(9, 'Dock', 0, 0, 2000, 2000, layer=20), window(8, 'Ghost', 0, 0, 2000, 2000, layer=3, alpha=0),
           window(7, 'Tibia', 100, 100, 50, 50, layer=101), window(6, 'Notes', 90, 90, 100, 100, layer=3),
           window(1, 'Tibia', 0, 30, 1000, 700), window(5, 'Safari', 0, 0, 2000, 2000)]


@pytest.mark.parametrize('point, owner', [((110, 110), None), ((95, 95), 'Notes'), ((500, 500), None), ((1500, 500), 'Safari')])
def test_what_covers_a_place_in_the_game(point, owner):
    assert covering(point, window_list=WINDOWS) == owner


def test_a_menu_of_its_own_belongs_to_the_picture():
    assert windows_over(GameWindow(1, 0, 30, 1000, 700), window_list=WINDOWS) == [GameWindow(7, 100, 100, 50, 50)]

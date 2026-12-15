"""The App as the interface uses it, with a drawn game: settings, setup, the session and what blocks it."""

from copy import deepcopy
import json
import threading
import time
from unittest.mock import Mock

import pytest

from src import auto_rings, history, incidents, screen_setup
from src.managers import config_manager as config
from src.web_bridge import WebBridge
from src.web_server import NotFound, Refused
from tests.fake_bot import AMULET, BED, BOOTS, PLACES, RING, SAVED, FakeGame, Loop, install, make_app, number_area


@pytest.fixture
def world(tmp_path, monkeypatch):
    class World:
        game, loop, saved = FakeGame(), Loop(), SAVED

        def open(self, **changes):
            self.app = make_app(self.game, self.loop, {**SAVED, **changes})
            self.bridge = WebBridge(self.app, to_front=Mock())
            return self

        def run(self, seconds=0.0, until=None):
            deadline = time.monotonic() + (10 if until else seconds)
            while time.monotonic() < deadline and not (until and until()):
                self.app.pump()
                self.loop.run_due()
                time.sleep(0.005)
            assert not until or until()

        def tell(self, command, **body):
            """What the page does: the request waits on its own thread."""
            answer = []

            def ask():
                try:
                    answer.append(self.bridge.commands()[command](body))
                except Exception as exc:
                    answer.append(exc)
            threading.Thread(target=ask).start()
            self.run(until=lambda: answer)
            if isinstance(answer[0], Exception):
                raise answer[0]
            return json.loads(json.dumps(answer[0]))

        def issues(self):
            return [found['text'] for found in self.app.start_issues()]

    monkeypatch.setattr('src.app.COUNTDOWN', 0)
    monkeypatch.setattr('src.screen_setup.TEST_COUNTDOWN', 0)
    install(World.game, tmp_path, monkeypatch.setattr)
    world = World().open()
    yield world
    world.app.close()


def area(x, y, w, h):
    return {'x': x, 'y': y, 'w': w, 'h': h}


# --- starting and stopping

def test_a_session_from_start_to_history(world):
    s = world
    s.game.mana, s.game.soul = 1000, 112
    assert s.tell('start')['session']['mode'] in ('countdown', 'running')
    s.run(until=lambda: s.app.runner.record.casts)
    assert s.tell('stop')['session']['ended']['title'] == 'You stopped it'
    s.run(until=lambda: history.sessions())
    past, = history.sessions()
    assert (past['casts'], past['runes'], past['mana'], past['why']) == (1, 3, 985, 'You stopped it')
    assert past['character'] == 'Your character is still logged in.'
    lines = [line['text'] for line in history.log_between(past['start'] - 1000, past['end'] + 1000)]
    assert 'Runes: pressed F11' in lines and not any(line.startswith('Scheduler') for line in lines)
    assert s.tell('done')['session']['mode'] == 'idle'


def test_stop_during_the_countdown(world, monkeypatch):
    monkeypatch.setattr('src.app.COUNTDOWN', 5)
    s = world
    session = s.tell('start')['session']
    assert (session['mode'], session['count']) == ('countdown', 5)
    with pytest.raises(Refused, match='already running'):
        s.tell('start')
    assert s.tell('stop')['session']['mode'] == 'idle' and s.app.runner is None


def test_settings_that_broke_during_the_countdown_cancel_the_start(world, monkeypatch):
    s = world
    monkeypatch.setattr('src.app.COUNTDOWN', 1)
    s.tell('start')
    s.tell('area', id='soul', area=None)
    s.run(until=lambda: not s.app.starting)
    assert s.app.runner is None and not s.app.bot_running


def test_a_second_start_waits_for_the_last_session(world):
    s = world
    s.app._worker = Mock(is_alive=Mock(return_value=True))
    with pytest.raises(Refused, match='still stopping'):
        s.tell('start')
    s.app._worker = None


def test_a_crash_ends_the_session_with_the_reason(world):
    s = world
    s.tell('start')
    s.app.runner.tick = Mock(side_effect=RuntimeError('boom'))
    s.run(until=lambda: not s.app.bot_running)
    s.run(until=lambda: history.incident_list())
    assert s.bridge.state()['session']['ended'] == {'title': 'Stopped after an error', 'character': 'boom', 'bad': True}
    assert 'bot_crash' in [incident['kind'] for incident in history.incident_list()]


# --- what blocks Start

def test_each_thing_to_fix_names_its_place(world):
    s = world.open(ring_enabled=True, restock_enabled=True, boots_enabled=True, foods=[], soul_region=None, chat_enabled=True,
                   chat_messages=[], chat_text='exura', ring_key='')
    found = {(i['page'], i['sub']): i['text'] for i in s.app.start_issues()}
    assert set(found) == {('screen', 'soul'), ('screen', 'capacity'), ('screen', 'ring'), ('screen', 'boots'),
                          ('screen', 'containers'), ('activities', 'ring'), ('activities', 'food'), ('activities', 'chat')}
    with pytest.raises(Refused, match='Select the soul area'):
        s.tell('start')


def test_nothing_switched_on_or_no_game(world):
    s = world
    s.game.open = False
    assert s.issues() == ['Tibia is not open, or its window is minimized.']
    s.open(rune_enabled=False, food_enabled=False)
    assert s.issues() == ['Switch on at least one activity.']


def test_an_unfinished_flow_blocks_start(world):
    s = world
    routine = deepcopy(s.app.runtime_settings['routine'])
    routine['flow']['rules'].append({'id': 'new', 'from': 'runemaking', 'to': None, 'when': []})
    s.tell('save', spells=routine['spells'], flow=routine['flow'], draft=None)
    assert 'Your flow has' in s.issues()[0] and s.app.start_issues()[0]['page'] == 'flow'


def test_casting_switched_off_needs_no_mana(world):
    s = world.open(rune_enabled=False, mana_region=None, soul_region=None)
    assert s.issues() == []


def test_a_key_that_cannot_be_pressed(world):
    s = world
    routine = deepcopy(s.app.runtime_settings['routine'])
    routine['spells'][0]['hotkey'] = 'Volume up'
    s.tell('save', **routine, draft=None)
    assert s.issues() == ['The bot cannot press Volume up: choose another hotkey.']


# --- saving

def test_flow_edits_wait_while_a_session_runs_and_count_for_the_next_one(world):
    s = world
    routine = s.app.runtime_settings['routine']
    edited = deepcopy(routine['flow'])
    edited['phases'][0]['label'] = 'Casting'
    s.tell('start')
    state = s.tell('save', spells=routine['spells'], flow=routine['flow'], draft=edited)
    assert state['flow'] == routine['flow'] and state['draft'] == edited
    assert s.app.runner.phase.label == 'Making runes'
    s.tell('save', spells=routine['spells'], flow=edited, draft=None)
    s.run(until=lambda: s.app.runner.phase.label == 'Casting')
    s.tell('save', spells=routine['spells'], flow=edited, draft=routine['flow'])
    s.tell('stop')
    s.run(until=lambda: s.app.runtime_settings['routine_draft'] is None)
    assert s.app.runtime_settings['routine']['flow'] == routine['flow']
    assert json.loads(open(config.SETUP_FILE).read())['routine_blocks']['flow'] == routine['flow']


def test_something_that_is_not_a_flow_is_refused(world):
    s, before = world, world.app.runtime_settings['routine']
    for body in ({'spells': [], 'flow': [], 'draft': None}, {'flow': {}}, {'setup': {}}, {'spells': 1, 'flow': before['flow'], 'draft': None}):
        with pytest.raises(Refused):
            s.tell('save', **body)
    assert s.app.runtime_settings['routine'] == before


def test_activities_are_saved_and_a_food_keeps_its_area(world):
    s = world
    s.tell('picture')
    s.tell('area', id='food_food1', area=area(*number_area('food', 2)))
    setup = s.bridge.state()['setup']
    setup['foods'] = [{'id': 'f_new', 'hotkey': 'F10', 'name': 'Ham'}, {**setup['foods'][0], 'hotkey': 'F7', 'name': 'Mushrooms'}]
    setup.update(messages='hm\nexura\n\nbrb', ringOn='F3', skipEmpty=True)
    setup['every']['dance'] = {'from': 3, 'to': None}
    state = s.tell('save', setup=setup)
    assert state['setup'] == setup and state['refused'] == [{'line': 2, 'why': 'this matches a real spell; use a typo'}]
    values = s.app.runtime_settings
    assert values['chat_messages'] == ['hm', 'brb'] and (values['dance_interval'], values['dance_interval_max']) == (3, None)
    assert [food['region'] for food in values['foods']] == [None, list(number_area('food', 2))]
    setup['every']['food'] = {'from': 9, 'to': 3}
    with pytest.raises(Refused, match='Maximum'):
        s.tell('save', setup=setup)


def test_a_switch(world):
    s = world
    assert s.tell('switch', name='chat', on=True)['on']['chat'] is True
    assert json.loads(open(config.SETUP_FILE).read())['chat_enabled'] is True
    for body in ({'name': 'timer', 'on': True}, {'name': 'cast', 'on': 'yes'}, {}):
        with pytest.raises(Refused):
            s.tell('switch', **body)


# --- the screen

def test_areas_are_read_from_the_picture_that_is_shown(world):
    s = world
    assert s.bridge.state()['screen']['picture'] is None
    with pytest.raises(Refused, match='Take a picture'):
        s.tell('area', id='capacity', area=area(1, 1, 5, 5))
    screen = s.tell('picture')['screen']
    assert screen['size'] == {'w': 1000, 'h': 700} and screen['seen']['soul'] == {'ok': True, 'text': 'Reads 112', 'value': 112}
    s.game.soul = 90
    x, y, w, h = number_area('capacity', 3)
    screen = s.tell('area', id='capacity', area=area(x, y, w, h))['screen']
    assert screen['seen']['capacity']['value'] == 400 and screen['seen']['soul']['value'] == 112
    assert not s.tell('area', id='capacity', area=area(x + 5, y, w, h))['screen']['seen']['capacity']['ok']
    assert s.tell('area', id='capacity', area=area(0, 0, 20, 12))['screen']['seen']['capacity']['ok'] is False
    for wrong in (area(990, 0, 20, 12), area(-1, 0, 20, 12), area(0, 0, 0, 12)):
        with pytest.raises(Refused, match='inside'):
            s.tell('area', id='capacity', area=wrong)
    assert s.bridge.picture('')[0].startswith(b'\x89PNG')


def test_the_ring_needs_a_picture_of_its_own_place(world):
    s = world
    s.tell('picture')
    s.tell('switch', name='ring', on=True)
    assert s.issues() == ['Select the ring slot area.']
    s.tell('area', id='ring', area=area(*RING))
    assert s.issues() == ['Keep a picture of the empty ring slot.']
    with pytest.raises(NotFound):
        s.bridge.reference('ring')
    assert s.tell('keep', id='ring')['screen']['seen']['ring']['text'] == 'The slot is empty'
    assert s.issues() == [] and s.bridge.reference('ring')[1] == 'image/png'
    s.game.ring = True
    assert 'something is in the slot' in s.tell('picture')['screen']['seen']['ring']['text']
    s.tell('area', id='ring', area=area(RING[0] + 1, *RING[1:]))
    assert s.issues() == ['Keep a picture of the empty ring slot.'] and auto_rings.load_empty_slot(RING) is not None


def test_a_new_ring_picture_counts_for_the_running_session(world):
    s = world
    s.tell('picture')
    s.tell('area', id='ring', area=area(*RING))
    s.tell('keep', id='ring')
    s.tell('switch', name='ring', on=True)
    s.tell('start')
    s.run(until=lambda: s.app.ring_bot.template is not None)
    before = s.app.ring_bot.template
    s.tell('keep', id='ring')
    s.run(until=lambda: s.app.ring_bot.template is not None and s.app.ring_bot.template is not before)


def test_digits_are_taught_from_the_picture(world):
    s = world
    s.game.food = 47
    s.tell('picture')
    screen = s.tell('area', id='food_food1', area=area(*number_area('food', 2)))['screen']
    assert screen['missingDigits']['food'] == ['4', '7'] and not screen['seen']['food_food1']['ok']
    with pytest.raises(Refused, match='2 digits'):
        s.tell('teach', id='food_food1', text='4')
    with pytest.raises(Refused, match='number you see'):
        s.tell('teach', id='food_food1', text='ab')
    screen = s.tell('teach', id='food_food1', text='47')['screen']
    assert screen['missingDigits']['food'] == [] and screen['seen']['food_food1']['value'] == 47


def test_containers_get_a_role_and_restocking_can_be_tried(world):
    s = world
    bags = s.tell('picture')['screen']['bags']
    assert [bag['slots'] for bag in bags] == [20, 20, 20] and all(bag['picture'].startswith('data:image/png') for bag in bags)
    for bag, role in zip(bags, ('deposit', 'supply', 'work')):
        screen = s.tell('role', id=bag['id'], role=role)['screen']
    assert [bag['role'] for bag in screen['bags']] == ['deposit', 'supply', 'work'] and screen['missingRoles'] == []
    with pytest.raises(Refused):
        s.tell('role', id='7', role='work')
    s.tell('area', id='capacity', area=area(*number_area('capacity', 3)))
    s.tell('test', what='restock')
    s.run(until=lambda: s.app.screen.test['done'])
    assert s.app.screen.test['ok'] and 'arrived' in s.app.screen.test['text'] and len(s.game.bags.drags) == 1


def test_tests_only_click_in_tibia_and_never_during_a_session(world):
    s = world
    with pytest.raises(Refused, match='bed first'):
        s.tell('test', what='bed')
    s.tell('picture')
    s.tell('area', id='bed', area=area(*BED))
    s.game.focused, s.app.feature_manager.test_bed = False, Mock()
    s.tell('test', what='bed')
    s.run(until=lambda: s.app.screen.test['done'])
    assert 'not in front' in s.app.screen.test['text']
    s.app.feature_manager.test_bed.assert_not_called()
    s.tell('start')
    with pytest.raises(Refused, match='Stop the session'):
        s.tell('test', what='bed')


def test_a_test_can_be_cancelled(world, monkeypatch):
    monkeypatch.setattr('src.screen_setup.TEST_COUNTDOWN', 5)
    s = world
    s.tell('picture')
    s.tell('area', id='bed', area=area(*BED))
    assert s.tell('test', what='bed')['screen']['test']['count'] == 5
    with pytest.raises(Refused, match='test first'):
        s.tell('start')
    assert s.tell('test_cancel')['screen']['test'] is None


def test_another_window_size_offers_the_old_areas_moved_and_brings_them_back(world):
    s = world
    s.game.size = (1200, 800)
    assert s.issues()                       # seen once: the window could be on its way
    texts = s.issues()
    assert 'Check where the mana is now.' in texts and 'Check where the soul is now.' in texts
    assert s.bridge.state()['otherSizes'] == ['1000x700']
    areas = s.tell('picture')['screen']['areas']
    x, y, w, h = number_area('mana', 4)
    assert areas['mana'] == {**area(x + 200, y, w, h), 'guess': True}
    s.tell('area', id='mana', area=area(x + 200, y, w, h))
    assert s.app.runtime_settings['mana_region']['window'] == {'width': 1200, 'height': 800, 'scale': 1}
    s.game.size = (1000, 700)
    s.tell('picture')
    assert s.issues() == [] and s.app.runtime_settings['mana_region']['left'] == x
    assert s.bridge.state()['otherSizes'] == []


def test_no_picture_without_tibia(world):
    world.game.open = False
    with pytest.raises(Refused, match='not open'):
        world.tell('picture')


# --- history

def test_a_session_cut_off_by_a_crash_is_kept(world):
    s = world
    s.tell('start')
    record = s.app.runner.record
    history.save(record)
    assert history.sessions(running=record.started_at)[0]['end'] is None
    past = history.sessions()[0]
    assert past['why'] == 'MiniBot closed or crashed' and past['end'] == past['track'][-1]['to']


def test_incidents_come_with_their_picture_and_numbers(world):
    world.game.open = True
    incidents.report('Soul count unreadable', {'soul': {'value': 7}, 'mana': {'value': 900}, 'flow': {'label': 'Low soul'}},
                     kind='soul_unreadable', background=False)
    found, = history.incident_list()
    assert (found['title'], found['kind'], found['phase'], found['soul'], found['mana']) == (
        'Soul count unreadable', 'soul_unreadable', 'Low soul', 7, 900)
    assert found['picture'] and world.bridge.incident(found['id'])[0].startswith(b'\x89PNG')
    for name in ('../setup', 'x', found['id'] + '/..'):
        with pytest.raises(NotFound):
            world.bridge.incident(name)


# --- threads

def test_requests_run_on_the_apps_thread(world):
    names = []
    asker = threading.Thread(target=lambda: names.append(world.bridge.on_app(lambda: threading.current_thread().name)))
    asker.start()
    world.run(until=lambda: names)
    assert names == [threading.current_thread().name]


def test_a_command_the_page_gave_up_on_is_not_done_later(world, monkeypatch):
    monkeypatch.setattr('src.web_bridge.ANSWER_SECONDS', 0.01)
    done = Mock()
    with pytest.raises(TimeoutError):
        world.bridge.on_app(done)
    world.run(0.05)
    done.assert_not_called()


# --- blocks the user made

AMULET_BLOCK = {'id': 'o_1', 'name': 'Amulet', 'kind': 'slot', 'hotkey': 'F6', 'offHotkey': 'Shift+F6', 'when': [],
                'every': None}
POTION = {'id': 'o_2', 'name': 'Mana potion', 'kind': 'press', 'hotkey': 'F5', 'every': 1,
          'when': [{'sensor': 'mana', 'op': '<', 'value': 600}]}


def use(s, *own, **blocks):
    """Save these blocks, and put {phase id: blocks} into the flow."""
    routine = deepcopy(s.app.runtime_settings['routine'])
    for phase in routine['flow']['phases']:
        phase['blocks'] += blocks.get(phase['id'], [])
    return s.tell('save', spells=routine['spells'], flow=routine['flow'], draft=None, own=list(own))


def test_an_amulet_needs_no_code_only_a_hotkey_and_an_area(world):
    s = world
    s.game.mana = 100                       # no casts, so nothing but the amulet happens
    use(s, AMULET_BLOCK)
    assert not s.issues()                   # no phase has it yet
    use(s, AMULET_BLOCK, runemaking=[{'kind': 'slot', 'own': 'o_1', 'keep': 'on'}])
    assert s.issues() == ['Select the Amulet slot area.']
    s.tell('picture')
    s.tell('area', id='slot_o_1', area=area(*AMULET))
    assert s.issues() == ['Keep a picture of the empty Amulet slot.']
    assert s.tell('keep', id='slot_o_1')['screen']['seen']['slot_o_1']['text'] == 'The slot is empty'
    assert s.bridge.reference('slot_o_1')[1] == 'image/png' and not s.issues()
    s.tell('start')
    s.run(until=lambda: s.game.amulet)
    assert 'f6' in s.game.pressed and 'f8' not in s.game.pressed
    routine = deepcopy(s.app.runtime_settings['routine'])
    routine['flow']['phases'][0]['blocks'][-1]['keep'] = 'off'
    s.tell('save', **routine, draft=None)
    s.run(until=lambda: not s.game.amulet)
    assert 'shift+f6' in s.game.pressed
    s.run(until=lambda: 'Off in this phase' in s.bridge.state()['activities']['own:o_1']['text'])
    assert s.game.pressed.count('shift+f6') == 1


def test_a_potion_is_drunk_while_its_condition_is_true(world):
    s = world
    s.game.mana = 250
    use(s, POTION, runemaking=[{'kind': 'press', 'own': 'o_2'}])
    assert not s.issues()
    s.tell('start')
    s.run(until=lambda: 'f5' in s.game.pressed)
    s.run(until=lambda: s.game.mana >= 600)
    drunk = s.game.pressed.count('f5')
    assert drunk <= 3
    s.run(1.5)
    assert s.game.pressed.count('f5') == drunk
    assert s.bridge.state()['activities']['own:o_2']['text'].startswith('When mana < 600')


def test_an_own_block_says_what_it_misses_and_can_be_switched_off(world):
    s = world
    here = {'runemaking': [{'kind': 'press', 'own': 'o_2'}]}
    use(s, {**POTION, 'hotkey': '', 'when': [{'sensor': 'mana', 'op': '<', 'value': None}]}, **here)
    assert s.issues() == ['Mana potion: choose its hotkey.', 'Mana potion: mana needs a number.']
    blanks = {**POTION, 'when': [{'sensor': 'blanks', 'op': '<', 'value': 5}]}
    use(s, blanks)
    assert s.issues() == ['Mana potion: blank runes is not known while that activity is off.']
    use(s, {**blanks, 'off': True})
    assert s.issues() == []
    with pytest.raises(Refused):
        use(s, {**POTION, 'id': '../../x'})
    with pytest.raises(Refused):
        use(s, POTION, POTION)


def test_areas_and_pictures_of_own_slots_follow_the_window_size(world):
    s = world
    use(s, AMULET_BLOCK, runemaking=[{'kind': 'slot', 'own': 'o_1', 'keep': 'on'}])
    s.tell('picture')
    s.tell('area', id='slot_o_1', area=area(*AMULET))
    s.tell('keep', id='slot_o_1')
    s.game.size = (1200, 800)
    shown = s.tell('picture')['screen']
    assert shown['areas']['slot_o_1'] == {**area(AMULET[0] + 200, *AMULET[1:]), 'guess': True} and 'slot_o_1' not in shown['kept']
    s.game.size = (1000, 700)
    shown = s.tell('picture')['screen']
    assert shown['areas']['slot_o_1'] == area(*AMULET) and 'slot_o_1' in shown['kept']


# --- dry run

def dry_run(s, **start):
    routine = s.app.runtime_settings['routine']
    return s.tell('dry_run', spells=routine['spells'], flow=routine['flow'], own=routine['own'], start=start)


def test_a_dry_run_plays_hours_and_touches_nothing(world, tmp_path):
    s = world
    before = (tmp_path / 'session.log').read_text() if (tmp_path / 'session.log').exists() else ''
    answer = dry_run(s, soul=20, blanks=1000)
    assert answer['ended'] and answer['seconds'] == 245 * 60 and not answer['errors']
    assert [step['label'] for step in answer['steps'][:3]] == ['Making runes', 'Low soul', 'Making runes']
    assert answer['count']['Sudden death'] * 3 == answer['runes'] > 100
    assert answer == dry_run(s, soul=20, blanks=1000)
    assert s.game.pressed == [] and not s.app.bot_running
    log = (tmp_path / 'session.log')
    assert (log.read_text() if log.exists() else '') == before


def test_a_dry_run_shows_what_own_blocks_and_counters_do(world):
    s = world
    use(s, POTION, AMULET_BLOCK, runemaking=[{'kind': 'press', 'own': 'o_2'}, {'kind': 'slot', 'own': 'o_1', 'keep': 'on'}])
    routine = deepcopy(s.app.runtime_settings['routine'])
    routine['flow']['rules'].insert(0, {'id': 'r', 'from': '*', 'to': 'end', 'when': [{'sensor': 'session_runes', 'op': '>=', 'value': 60}]})
    s.tell('save', **routine, draft=None)
    answer = dry_run(s, soul=200)
    assert answer['runes'] == 60 and answer['count']['Amulet put on'] == 1 and answer['count']['Mana potion'] > 10
    assert answer['steps'][-1]['why'].startswith('runes made')


def test_a_dry_run_says_why_it_cannot(world):
    s = world
    routine = s.app.runtime_settings['routine']
    broken = {**routine['flow'], 'rules': [{'id': 'r', 'from': 'runemaking', 'to': None, 'when': []}]}
    with pytest.raises(Refused, match='cannot run yet'):
        s.tell('dry_run', spells=routine['spells'], flow=broken, own=[], start={})
    with pytest.raises(Refused, match='numbers'):
        dry_run(s, soul='many')


def test_the_game_can_be_watched_without_touching_the_setup(world):
    s = world
    data, kind = s.bridge.view('')
    sharp, _ = s.bridge.view('sharp')
    assert kind == 'image/jpeg' and data.startswith(b'\xff\xd8') and sharp.startswith(b'\xff\xd8')
    assert s.bridge.state()['screen']['picture'] is None
    s.game.open = False
    with pytest.raises(Refused, match='not open'):
        s.bridge.view('')


# --- listening

def test_a_message_in_the_game_reaches_the_page(world):
    s = world
    s.tell('switch', name='listen', on=True)
    s.game.mana = 1000
    s.tell('start')
    s.run(until=lambda: s.app.runner and s.app.runner.listening.hears)
    s.game.written = 'Tarn Hollis', 'are you there?', True
    told = 'Tarn Hollis wrote privately: are you there?'
    # The message and its line in the session are two steps of the bot's thread: wait for both.
    s.run(until=lambda: told in [event['text'] for event in s.bridge.state()['session']['events']])
    state = s.bridge.state()
    assert [(m['name'], m['text'], m['private']) for m in state['session']['heard']] == [('Tarn Hollis', 'are you there?', True)]
    assert state['session']['readings']['written_to'] is True
    s.run(until=lambda: 'Tarn Hollis' in s.bridge.state()['activities']['listen']['text'])
    assert state['session']['unanswered']['names'] == ['Tarn Hollis']
    s.tell('no_answer')
    assert s.bridge.state()['session']['unanswered'] is None
    s.tell('stop')
    s.run(until=lambda: not s.app.bot_running)
    assert [m['text'] for m in s.bridge.history('')['sessions'][0]['chat']] == ['are you there?']


def test_names_that_do_not_count_are_saved(world):
    s = world
    s.tell('save', setup={**s.bridge.state()['setup'], 'ignoreNames': 'My Friend\n'})
    assert s.bridge.state()['setup']['ignoreNames'] == 'My Friend\n' and config.load_value('listen_ignore') == 'My Friend\n'


def test_a_dry_run_hears_nobody(world):
    s = world
    s.tell('switch', name='listen', on=True)
    assert not dry_run(s, soul=20)['errors']


# --- notifications

NOTICE = {'id': 'o_3', 'name': 'Someone writes', 'kind': 'notify', 'hotkey': '', 'text': 'Someone is talking to you', 'urgent': True,
          'when': [{'sensor': 'written_to', 'op': 'is', 'value': True}], 'every': 60}


def test_your_phone_is_told_and_then_left_alone(world):
    s = world
    s.tell('switch', name='listen', on=True)
    use(s, NOTICE, runemaking=[{'kind': 'notify', 'own': 'o_3'}], end=[{'kind': 'notify', 'own': 'o_3'}])
    assert s.issues() == []
    s.tell('start')
    s.run(until=lambda: s.app.runner and s.app.runner.listening.hears)
    s.game.written = 'Tarn Hollis', 'my secret plan', True
    s.run(until=lambda: s.game.phone)
    assert s.game.phone == [{'message': 'Someone is talking to you', 'priority': 2, 'retry': 30, 'expire': 600}]
    s.run(until=lambda: s.bridge.state()['activities']['own:o_3']['text'].startswith('Sent'))
    s.tell('no_answer')
    s.run(until=lambda: 'called off' in s.game.phone)


def test_a_notification_needs_the_keys(world):
    s = world
    s.game.keys = False
    use(s, {**NOTICE, 'when': []}, runemaking=[{'kind': 'notify', 'own': 'o_3'}])
    assert s.issues() == ['Someone writes: save your Pushover keys in the Keychain.'] and not s.bridge.state()['notifyReady']
    s.game.keys = True
    s.app.refresh()
    s.bridge._issues_at = None
    assert s.issues() == [] and s.bridge.state()['notifyReady']


def test_a_test_notification(world):
    s = world
    use(s, NOTICE)
    s.tell('notify_test', id='o_3')
    assert s.game.phone[0]['message'] == 'Someone is talking to you' and s.game.phone[0]['expire'] == 120
    s.game.offline = True
    with pytest.raises(Refused, match='could not be reached'):
        s.tell('notify_test', id='o_3')


def test_a_dry_run_notifies_nobody(world):
    s = world
    use(s, {**NOTICE, 'when': []}, low_soul=[{'kind': 'notify', 'own': 'o_3'}])
    answer = dry_run(s, soul=20)
    assert answer['count'].get('Notifications') and not answer['errors'] and s.game.phone == []


def test_a_dry_run_of_somebody_writing(world):
    from tests.test_listening import TALK, TALK_RULES
    s = world
    flow = deepcopy(s.app.runtime_settings['routine']['flow'])
    flow['phases'].insert(0, {**TALK, 'blocks': []})
    flow['rules'] += TALK_RULES
    s.tell('switch', name='listen', on=True)
    s.tell('save', spells=s.app.runtime_settings['routine']['spells'], flow=flow, draft=None, own=[])

    def phases(**start):
        return [(step['phase'], step['at'] // 60) for step in dry_run(s, **start)['steps']]
    assert 'talking' not in {phase for phase, _ in phases()}
    assert phases(writesAfter=10)[1:] == [('talking', 10), ('end', 12)]
    talked = phases(writesAfter=10, answerAfter=1)
    assert talked[1:3] == [('talking', 10), ('runemaking', 16)]


# --- answering from the page

def test_an_answer_is_written_into_the_game(world):
    s = world
    s.tell('switch', name='listen', on=True)
    with pytest.raises(Refused, match='not running'):
        s.tell('answer', text='hi', to=None)
    s.tell('start')
    s.run(until=lambda: s.app.runner and s.app.runner.listening.hears)
    s.game.written = 'Tarn Hollis', 'are you there?', True
    s.run(until=lambda: s.bridge.state()['session']['unanswered'])
    with pytest.raises(Refused, match='did not write'):
        s.tell('answer', text='hi', to='Wick Amber')
    s.tell('answer', text='yes, hi', to='Tarn Hollis')
    s.run(until=lambda: s.bridge.state()['session']['answer']['state'] == 'sent')
    s.run(until=lambda: s.bridge.state()['session']['heard'][-1]['mine'])
    session = s.bridge.state()['session']
    assert session['heard'][-1]['text'] == 'yes, hi' and session['unanswered'] is None and s.game.draft == ''


def test_log_out_from_the_page(world):
    s = world
    s.tell('start')
    s.run(until=lambda: s.app.runner)
    s.tell('log_out')
    s.run(until=lambda: not s.app.bot_running)
    assert s.bridge.state()['session']['ended']['title'] == 'You ended it'
    with pytest.raises(Refused, match='not running'):
        s.tell('go_on')


def test_log_in_and_restart_tibia_from_the_page(world):
    s = world
    with pytest.raises(Refused, match='not running'):
        s.tell('log_in')
    s.tell('start')
    s.run(until=lambda: s.app.runner)
    with pytest.raises(Refused, match='needs macOS|in the game'):
        s.tell('restart_tibia')
    with pytest.raises(Refused, match='in the game|needs macOS'):
        s.tell('log_in')

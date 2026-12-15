"""Notifications to your phone: the service, and the block that uses it."""

from types import SimpleNamespace

import pytest

from src import notify
from src.flow import ANY, Condition, Flow, Phase, Transition
from src.routine import FlowError, check_flow, own_problem
from tests.test_bot_runner import session  # noqa: F401  (fixture)


# --- the service

@pytest.fixture
def pushover(monkeypatch):
    s = SimpleNamespace(asked=[], answers=[], saved={'user': 'U', 'token': 'T'})

    def ask(path, data=None):
        s.asked.append((path, data))
        answer = s.answers.pop(0) if s.answers else {'status': 1}
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(notify, '_ask', ask)
    monkeypatch.setattr(notify, '_saved', lambda account: s.saved.get(account))
    monkeypatch.setattr(notify, 'TRIES_AFTER', (0, 0, 0))
    monkeypatch.setattr(notify, 'ASK_SECONDS', 0)
    return s


def test_only_the_text_and_the_keys_are_sent(pushover):
    notice = notify.Notice('Someone is talking to you', False)
    notice.deliver()
    assert pushover.asked == [('messages.json', {'user': 'U', 'token': 'T', 'message': 'Someone is talking to you'})]
    assert notice.state == 'sent'


def test_an_urgent_one_is_followed_until_you_confirm_it(pushover):
    pushover.answers = [{'receipt': 'r1'}, {'acknowledged': 0}, {'acknowledged': 1}]
    notice = notify.Notice('x', True)
    notice.deliver()
    assert pushover.asked[0][1] == {'user': 'U', 'token': 'T', 'message': 'x', 'priority': 2, 'retry': 30, 'expire': 600}
    assert [path for path, _ in pushover.asked[1:]] == ['receipts/r1.json?token=T'] * 2 and notice.state == 'seen'


def test_called_off_it_stops_repeating(pushover):
    pushover.answers = [{'receipt': 'r1'}, notify.NotSent('offline'), {}]
    notice = notify.Notice('x', True)
    notice.send()
    notice.over()
    notice.follow()
    assert [path for path, _ in pushover.asked] == ['messages.json'] + ['receipts/r1/cancel.json'] * 2


def test_over_before_it_was_sent_it_is_not_sent(pushover):
    notice = notify.Notice('x', True)
    notice.over()
    notice.deliver()
    assert pushover.asked == []


def test_it_tries_again_when_the_mac_is_offline_but_not_with_a_wrong_key(pushover):
    pushover.answers = [notify.NotSent('offline'), {'status': 1}]
    notice = notify.Notice('x', False)
    notice.deliver()
    assert notice.state == 'sent' and len(pushover.asked) == 2
    pushover.asked.clear()
    pushover.answers = [notify.NotSent('token is invalid', final=True)]
    notice = notify.Notice('x', False)
    notice.deliver()
    assert (notice.state, notice.why, len(pushover.asked)) == ('failed', 'token is invalid', 1)


def test_without_both_keys_there_are_none(pushover):
    pushover.saved = {'user': 'U'}
    assert notify.keys() is None
    notice = notify.Notice('x', False)
    notice.deliver()
    assert (notice.state, pushover.asked) == ('failed', [])
    pushover.saved['token'] = 'T'
    assert notify.keys() is None            # looked just now
    assert notify.keys(again=True) == {'user': 'U', 'token': 'T'}


def test_errors_never_show_an_address(monkeypatch):
    """The address of a receipt has the token in it."""
    monkeypatch.undo()
    monkeypatch.setattr(notify, 'API', 'http://127.0.0.1:9/')
    with pytest.raises(notify.NotSent) as failed:
        notify._ask('receipts/r1.json?token=SECRET')
    assert 'SECRET' not in str(failed.value) and failed.value.__suppress_context__


# --- the block

WROTE = {'sensor': 'written_to', 'op': 'is', 'value': True}


@pytest.fixture
def phone(session):  # noqa: F811
    s = session
    s.sent, s.known = [], {'written_to': False}

    def send(text, urgent):
        notice = SimpleNamespace(text=text, urgent=urgent, state='sent', why=None, calls=[])
        notice.over = lambda: notice.calls.append('over')
        s.sent.append(notice)
        return notice
    s.runner.notify = send
    s.runner.get_ready = lambda: {'own:n'}
    readings = s.runner.readings
    s.runner.readings = lambda now: {**readings(now), **s.known}

    def use(*phases, rules=(), **item):
        s.runner._make_own([{'id': 'n', 'name': 'Talk', 'kind': 'notify', 'hotkey': '', 'when': [], 'every': None, 'text': 'Hi', **item}])
        s.runner.engine.replace(Flow(phases[0].id, phases, tuple(rules)), s.clock[0])
    s.runner._sync_flow = lambda values, now: None

    def look(after=1, **known):
        s.known.update(known)
        s.clock[0] += after
        s.runner.tick()
        return len(s.sent)
    s.use, s.look = use, look
    return s


HERE = (('n', 'on'),)


def test_once_each_time_it_becomes_true(phone):
    s = phone
    s.use(Phase('a', 'A', own=HERE), when=[WROTE], urgent=True)
    assert s.look() == 0
    assert s.look(written_to=True) == 1 and (s.sent[0].text, s.sent[0].urgent) == ('Hi', True)
    assert s.look(after=600) == 1
    assert s.look(written_to=False) == 1 and s.sent[0].calls      # you answered: it stops repeating
    assert s.look(written_to=True) == 2


def test_not_again_before_the_pause_is_over(phone):
    s = phone
    s.use(Phase('a', 'A', own=HERE), when=[WROTE], every=100)
    s.look(written_to=True)
    s.look(written_to=False)
    assert s.look(after=50, written_to=True) == 1
    assert s.look(after=50) == 2


def test_not_knowing_is_not_the_same_as_no(phone):
    s = phone
    s.use(Phase('a', 'A', own=HERE), when=[WROTE])
    s.look(written_to=True)
    del s.known['written_to']
    s.look(after=100)
    assert not s.sent[0].calls
    assert s.look(after=100, written_to=True) == 1


def test_it_does_not_wait_for_tibia_in_front(phone):
    s = phone
    s.use(Phase('a', 'A', own=HERE), when=[WROTE])
    s.runner.guard_game_focus = True
    s.runner.get_context = lambda: None
    assert s.look(written_to=True) == 1


def test_when_a_phase_begins_and_until_it_is_left(phone):
    s = phone
    s.use(Phase('a', 'A'), Phase('b', 'B', own=HERE), rules=[
        Transition('a', 'b', (Condition('written_to', 'is', True),)), Transition('b', 'a', (Condition('written_to', 'is', False),))])
    assert s.look() == 0
    assert s.look(written_to=True) == 1
    assert s.look(after=100) == 1 and not s.sent[0].calls
    s.look(written_to=False)
    assert s.runner.phase.id == 'a' and s.sent[0].calls


def test_only_a_phase_that_has_it_notifies(phone):
    s = phone
    s.use(Phase('a', 'A'), when=[WROTE])
    assert s.look(written_to=True) == 0


@pytest.mark.parametrize('when', [[], [WROTE]])
def test_the_end_of_the_session(phone, when):
    s = phone
    s.use(Phase('a', 'A'), Phase('end', 'End', ends_session=True, own=HERE), when=when,
          rules=[Transition(ANY, 'end', (Condition('phase_minutes', '>=', 1),))])
    s.look()
    s.look(after=61)
    assert len(s.sent) == 1 and s.stop.is_set() and not s.sent[0].calls


def test_a_failed_one_is_told_once(phone):
    s = phone
    kinds = []
    s.runner.on_incident = lambda reason, kind, details: kinds.append(kind)
    s.use(Phase('a', 'A', own=HERE), when=[WROTE])
    s.look(written_to=True)
    s.sent[0].state, s.sent[0].why = 'failed', 'Pushover could not be reached.'
    s.look()
    s.look()
    assert kinds == ['notify_failed']
    status = s.runner.status_snapshot()
    assert 'Pushover could not be reached.' in status['own:n'] and status['own:n_paused']


def test_stop_calls_it_off(phone):
    s = phone
    s.use(Phase('a', 'A', own=HERE), when=[WROTE], urgent=True)
    s.look(written_to=True)
    for block in s.runner.blocks:
        block.stopped()
    assert s.sent[0].calls


def test_what_a_flow_may_have():
    def flow(*blocks):
        return {'initial': 'a', 'phases': [{'id': 'a', 'label': 'A', 'blocks': list(blocks)}], 'rules': []}
    check_flow(flow({'kind': 'end'}, {'kind': 'notify', 'own': 'n'}, {'kind': 'notify', 'own': 'm'}))
    with pytest.raises(FlowError):
        check_flow(flow({'kind': 'end'}, {'kind': 'food'}))
    item = {'id': 'n', 'name': 'N', 'kind': 'notify', 'hotkey': '', 'when': [], 'every': None}
    assert own_problem(item, set()) == 'write what it says'
    assert own_problem({**item, 'text': 'x'}, set()) is None
    assert 'not known' in own_problem({**item, 'text': 'x', 'when': [WROTE]}, set())


def test_it_tells_you_when_the_character_stays_out_of_the_game(phone):
    """Nothing else runs then, but a notification presses nothing."""
    s = phone
    s.runner.get_ready = lambda: {'own:n', 'relog'}
    s.values['relog_enabled'] = True
    s.runner.relogger = SimpleNamespace(in_game=False, out_since=s.clock[0], restarting=False,
                                        step=lambda values, context, now: None, status='')
    s.use(Phase('a', 'A', own=HERE), when=[{'sensor': 'out_minutes', 'op': '>=', 'value': 20}])
    assert s.look(after=60) == 0
    assert s.look(after=20 * 60) == 1
    assert not s.events                     # nothing was pressed
    s.runner.relogger.in_game, s.runner.relogger.out_since = True, None
    s.look()
    assert s.sent[0].calls == ['over']

from src.attempts import Attempts


def test_three_tries_each_with_time_to_show_its_result():
    tries = Attempts(limit=3, settle=5)
    for now in (0, 5, 10):
        assert not tries.settling(now) and not tries.used_up(now)
        tries.sent(now)
        assert tries.settling(now + 4.9)
    assert str(tries) == '3/3'
    assert not tries.used_up(14) and tries.used_up(15)      # the last one gets its time too


def test_success_gives_all_tries_back_but_not_the_wait():
    tries = Attempts(limit=2, settle=5)
    tries.sent(0)
    tries.clear()
    assert tries.count == 0 and tries.settling(4)
    tries.reset()
    assert not tries.settling(0)


def test_pauses_get_longer_and_the_last_one_repeats():
    tries = Attempts(limit=1, pauses=(60, 120, 300))
    now = 0
    for expected in (60, 120, 300, 300):
        tries.sent(now)
        assert tries.fail(now) == expected and tries.paused
        assert not tries.pause_over(now + expected - 1)
        now += expected
        assert tries.pause_over(now)
        tries.resume()
        assert not tries.paused and tries.count == 0
    tries.clear()
    assert tries.fail(now) == 60

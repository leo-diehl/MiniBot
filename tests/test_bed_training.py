from unittest.mock import Mock

import numpy as np
from PIL import Image

from src import bed_training
from src.bed_training import MAGIC_TRAIN_OFFSET, find_dialog, train_in_bed


def screen_with_dialog(at=(800, 600)):
    rng = np.random.default_rng(1)
    screen = Image.fromarray(rng.integers(40, 90, (1400, 2000, 3), dtype=np.uint8))   # stone-ish noise
    if at:
        screen.paste(Image.open(bed_training.TITLE_PATH).convert('RGB'), at)
    return screen


def test_finds_the_dialog_title_in_window_points():
    score, at = find_dialog(screen_with_dialog((800, 600)), 2)
    assert score > 0.99 and at == (400, 300)


def test_no_dialog_scores_low():
    score, _ = find_dialog(screen_with_dialog(None), 2)
    assert score < bed_training.MATCH_THRESHOLD


def fake_clock():
    now = [0.0]
    return now, (lambda s: now.__setitem__(0, now[0] + s)), (lambda: now[0])


def test_right_clicks_the_bed_then_train_on_the_magic_row():
    now, sleep, clock = fake_clock()
    click, press = Mock(), Mock()
    states = iter([{'in_game': True}, {'in_game': False}])
    assert train_in_bed((690, 430), Mock(), click, press, lambda: (screen_with_dialog((800, 600)), 2),
                        lambda: next(states), sleep=sleep, clock=clock)
    assert click.call_args_list[0].args == (690, 430, 'right')
    assert click.call_args_list[1].args == (400 + MAGIC_TRAIN_OFFSET[0], 300 + MAGIC_TRAIN_OFFSET[1], 'left')
    press.assert_not_called()


def test_no_dialog_closes_with_escape_and_reports_failure():
    now, sleep, clock = fake_clock()
    click, press = Mock(), Mock()
    assert not train_in_bed((690, 430), Mock(), click, press, lambda: (screen_with_dialog(None), 2),
                            lambda: {'in_game': True}, sleep=sleep, clock=clock)
    assert click.call_count == 1
    press.assert_called_once_with('escape')


def test_still_in_game_after_train_reports_failure():
    now, sleep, clock = fake_clock()
    press = Mock()
    assert not train_in_bed((690, 430), Mock(), Mock(), press, lambda: (screen_with_dialog((800, 600)), 2),
                            lambda: {'in_game': True}, sleep=sleep, clock=clock)
    press.assert_called_once_with('escape')


def test_dry_run_opens_the_dialog_then_escapes_without_training():
    from src.bed_training import test_bed as dry_run
    now, sleep, clock = fake_clock()
    click, press = Mock(), Mock()
    message, image = dry_run((690, 430), click, press, lambda: (screen_with_dialog((800, 600)), 2),
                             sleep=sleep, clock=clock)
    assert [c.args[2] for c in click.call_args_list] == ['right']      # never presses Train
    press.assert_called_once_with('escape')
    assert 'Dialog found' in message and image is not None


def test_dry_run_without_dialog_says_so():
    from src.bed_training import test_bed as dry_run
    now, sleep, clock = fake_clock()
    message, image = dry_run((690, 430), Mock(), Mock(), lambda: (screen_with_dialog(None), 2),
                             sleep=sleep, clock=clock)
    assert image is None and 'pillow' in message

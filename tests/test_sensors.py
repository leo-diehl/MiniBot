"""One list of sensors for the bot, its rules and the interface."""

import json
from pathlib import Path
from unittest.mock import patch

from src.flow import Condition, Spell
from src.readings import ScreenNumber
from src.screen_setup import NAMES
from src.sensors import SENSORS, needing
from tests.test_bot_runner import enable_mana, session  # noqa: F401  (fixture)


def test_the_interface_knows_the_same_sensors():
    """tests/shared/sensors.json is also checked against the interface (shared.test.ts)."""
    shared = json.loads((Path(__file__).parent / 'shared' / 'sensors.json').read_text())
    told = ('label', 'group', 'kind', 'readable', 'negative', 'needs')
    assert shared == {name: {key: getattr(sensor, key) for key in told if getattr(sensor, key)}
                      for name, sensor in SENSORS.items()}


def test_each_sensor_is_complete():
    for name, sensor in SENSORS.items():
        assert (sensor.kind == 'flag') == bool(sensor.negative), name
        assert sensor.area is None or sensor.area in NAMES, name
    assert needing('boots') == {'boots_worn', 'boots_out'}


def test_a_number_is_not_looked_at_unreadable_or_read():
    number = ScreenNumber(every=1)
    assert number.state == 'unchecked' and number.due(10) and not number.due(10.9) and number.due(11)
    number.saw(120, '', 11)
    assert number.state == 'unchecked' and number.waiting     # one look is not enough
    number.saw(120, '', 12)
    assert (number.state, number.value, number.seen) == ('read', 120, (120, 12))
    number.saw(None, 'covered', 13)
    assert (number.state, number.value, number.seen) == ('unknown', None, (120, 12))
    number.forget()
    assert number.state == 'unchecked' and number.due(13.1)
    number.failed()
    assert number.state == 'unknown'


def test_moving_the_area_looks_again_at_once():
    number = ScreenNumber(every=1)
    assert number.follow('here') and number.due(10)
    assert not number.follow('here') and not number.due(10.5)
    assert number.follow('there') and number.due(10.5)


def test_a_spell_is_ready_by_the_same_conditions_as_a_rule():
    when, = Spell('f5', mana=985).when
    assert when == Condition('mana', '>=', 985)
    assert [when.check(r) for r in ({'mana': 985}, {'mana': 984}, {'mana': None}, {})] == [True, False, None, None]
    assert Spell('f5', interval=60).when == ()


def test_old_mana_is_not_cast_on(session):  # noqa: F811
    """Mana read before Casting was switched off says nothing once it is on again."""
    s = session
    enable_mana(s, cost=530)
    s.runner.mana.confirm.required = 2
    mana = [500]

    def run(seconds):
        for _ in range(seconds * 2):
            s.clock[0] += 0.5
            s.runner.tick()
    with patch('src.managers.bot_runner.screen_reader.read_region', side_effect=lambda *a: (mana[0], 'match', 3)):
        run(3)
        mana[0] = 540
        s.values['rune_enabled'] = False
        s.runner.mana.value = 600           # plenty, when it was last looked at
        run(2)
        assert s.runner.mana.state == 'unchecked'
        mana[0] = 100                       # spent by hand meanwhile
        s.values['rune_enabled'] = True
        run(5)
    s.features.make_rune.assert_not_called()

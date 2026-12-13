"""Autosave validation, compatibility, and preservation of screen setup."""

import json
from unittest.mock import patch

import pytest

from src.managers import config_manager as config
from src.managers.settings_manager import DEFAULTS, SettingsManager, validate_settings
from src.routine import carry_over


@pytest.mark.parametrize('value', ['', '0', '-3', '1.5', 'abc'])
def test_invalid_interval_keeps_last_valid_value(value):
    valid, errors = validate_settings({'food_interval': value, 'ring_key': ' f4 '}, DEFAULTS)
    assert 'food_interval' not in valid
    assert 'food_interval' in errors
    assert valid['ring_key'] == 'f4'


def test_interval_pair_is_saved_together():
    valid, errors = validate_settings({'dance_interval': '10', 'dance_interval_max': '5'}, DEFAULTS)
    assert 'dance_interval_max' in errors
    assert 'dance_interval' not in valid
    assert 'dance_interval_max' not in valid


def test_fixed_interval_clears_randomized_maximum():
    previous = {**DEFAULTS, 'food_interval_max': 15}
    valid, errors = validate_settings({'food_interval': '7', 'food_interval_max': ''}, previous)
    assert not errors
    assert valid == {'food_interval': 7, 'food_interval_max': None}


def test_autosave_merges_latest_regions_and_preserves_unknown_settings(tmp_path, monkeypatch):
    path = tmp_path / 'setup.json'
    monkeypatch.setattr(config, 'SETUP_FILE', str(path))
    config.save_config({'custom_setting': 'keep', 'food_interval': 40})
    settings = SettingsManager()
    config.save_region((10, 20, 30, 40), 'ring_region')

    assert settings.update({'food_interval': '55', 'food_interval_max': '', 'rune_enabled': True}) == {}
    saved = json.loads(path.read_text())
    assert saved['custom_setting'] == 'keep'
    assert saved['food_interval'] == 55
    assert saved['rune_enabled'] is True
    assert saved['ring_region'] == {'left': 10, 'top': 20, 'width': 30, 'height': 40}


def test_legacy_food_migrates_without_writing_on_startup(tmp_path, monkeypatch):
    path = tmp_path / 'setup.json'
    monkeypatch.setattr(config, 'SETUP_FILE', str(path))
    original = {'food_key': 'f9', 'food_region': {'left': 1, 'top': 2, 'width': 3, 'height': 4}}
    config.save_config(original)
    settings = SettingsManager()
    assert settings.values['foods'] == [{'key': 'f9', 'region': [1, 2, 3, 4], 'id': 'food1', 'name': ''}]
    assert json.loads(path.read_text()) == original


def test_failed_save_keeps_runtime_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'SETUP_FILE', str(tmp_path / 'setup.json'))
    settings = SettingsManager()
    before = settings.snapshot()
    with patch.object(config, 'update_values', side_effect=OSError('disk full')):
        with pytest.raises(OSError):
            settings.update({'food_interval': '60', 'food_interval_max': ''})
    assert settings.snapshot() == before


def test_food_snapshot_is_independent_of_editor(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'SETUP_FILE', str(tmp_path / 'setup.json'))
    settings = SettingsManager()
    foods = [{'key': 'f9', 'region': [1, 2, 3, 4]}, {'key': '', 'region': None}]
    settings.update({'foods': foods})
    snapshot = settings.snapshot()
    foods[0]['key'] = 'f1'
    assert snapshot['foods'][0]['key'] == 'f9'
    assert settings.values['foods'] == snapshot['foods']
    assert len(snapshot['foods']) == 2


def test_interrupted_atomic_save_keeps_previous_file(tmp_path, monkeypatch):
    path = tmp_path / 'setup.json'
    monkeypatch.setattr(config, 'SETUP_FILE', str(path))
    config.save_config({'food_interval': 40})
    with patch.object(config.os, 'replace', side_effect=OSError('interrupted')):
        with pytest.raises(OSError):
            config.save_config({'food_interval': 80})
    assert json.loads(path.read_text()) == {'food_interval': 40}
    assert list(tmp_path.iterdir()) == [path]


OLD = {'rune_key': 'F11', 'rune_mana_enabled': True, 'rune_mana_cost': 985, 'rune_soul_enabled': True, 'rune_soul_minimum': 5}


def test_the_first_routine_comes_from_the_older_settings_which_stay_in_the_file(tmp_path, monkeypatch):
    path = tmp_path / 'setup.json'
    monkeypatch.setattr(config, 'SETUP_FILE', str(path))
    config.save_config(OLD)
    settings = SettingsManager()
    assert settings.values['routine']['spells'][0]['mana'] == 985
    settings.update({'ring_key': 'F8'})
    saved = json.loads(path.read_text())
    assert {key: saved[key] for key in OLD} == OLD and saved['routine_blocks'] == settings.values['routine']
    assert SettingsManager().values == settings.values


def test_the_routine_of_version_2_0_stays_in_the_file_so_going_back_works(tmp_path, monkeypatch):
    path = tmp_path / 'setup.json'
    monkeypatch.setattr(config, 'SETUP_FILE', str(path))
    phase = {'id': 'a', 'label': 'A', 'spell': None, 'ring': 'on', 'boots': 'on', 'paused': []}
    old = {'spells': [], 'flow': {'initial': 'a', 'phases': [phase], 'rules': []}}
    draft = {**old['flow'], 'phases': [{**phase, 'label': 'B'}]}
    config.save_config({'routine': old, 'routine_draft': draft})
    settings = SettingsManager()
    assert settings.values['routine']['flow']['phases'][0]['blocks'][0] == {'kind': 'ring', 'keep': 'on'}
    assert settings.values['routine_draft']['phases'][0]['label'] == 'B'
    settings.update({'routine': {'spells': [], 'flow': settings.values['routine_draft']}, 'routine_draft': None})
    saved = json.loads(path.read_text())
    assert saved['routine'] == old and saved['routine_draft'] == draft
    assert SettingsManager().values['routine']['flow']['phases'][0]['label'] == 'B'
    assert SettingsManager().values['routine_draft'] is None


def test_once_saved_the_routine_no_longer_follows_older_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'SETUP_FILE', str(tmp_path / 'setup.json'))
    config.save_config(OLD)
    SettingsManager().update({'ring_key': 'F8'})
    config.save_value('rune_mana_cost', 100)
    assert SettingsManager().values['routine']['spells'][0]['mana'] == 985


def test_a_broken_flow_of_an_older_version_does_not_keep_minibot_from_opening(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'SETUP_FILE', str(tmp_path / 'setup.json'))
    config.save_config({**OLD, 'flow': {'version': 1, 'phases': 'none'}})
    assert SettingsManager().values['routine']['flow']['initial'] == 'runemaking'


def test_a_flow_may_be_unfinished_but_must_be_a_flow():
    routine = carry_over(DEFAULTS)
    flow = routine['flow']
    unfinished = {**flow, 'rules': [*flow['rules'], {'id': 'r', 'from': 'runemaking', 'to': None, 'when': [
        {'sensor': 'soul', 'op': '<', 'value': None}]}]}
    assert validate_settings({'routine': {**routine, 'flow': unfinished}}, DEFAULTS)[1] == {}
    for broken in (None, [], {**routine, 'spells': 'F1'}, {**routine, 'more': 1}, {**routine, 'spells': [{'id': 's'}]},
                   {**routine, 'flow': {**flow, 'phases': [5]}}, {**routine, 'flow': {**flow, 'initial': None}},
                   {**routine, 'flow': {**flow, 'phases': [{**flow['phases'][0], 'blocks': [1]}]}},
                   {**routine, 'flow': {**flow, 'phases': [{**flow['phases'][0], 'minStay': True}]}},
                   {**routine, 'flow': {**flow, 'rules': [{**flow['rules'][0], 'when': [{'sensor': 'soul'}]}]}}):
        assert 'routine' in validate_settings({'routine': broken}, DEFAULTS)[1], broken


def test_the_removed_low_soul_choice_becomes_waiting(monkeypatch):
    from src.managers import config_manager
    from src.managers.settings_manager import SettingsManager
    monkeypatch.setattr(config_manager, 'load_config', lambda: {'rune_soul_mode': 'stop'})
    assert SettingsManager().values['rune_soul_mode'] == 'wait'

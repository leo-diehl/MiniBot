"""Autosave validation, compatibility, and preservation of screen setup."""

import json
from unittest.mock import patch

import pytest

from src.managers import config_manager as config
from src.managers.settings_manager import DEFAULTS, SettingsManager, validate_settings


@pytest.mark.parametrize('value', ['', '0', '-3', '1.5', 'abc'])
def test_invalid_interval_keeps_last_valid_value(value):
    valid, errors = validate_settings({'food_interval': value, 'ring_key': ' f4 '}, DEFAULTS)
    assert 'food_interval' not in valid
    assert 'food_interval' in errors
    assert valid['ring_key'] == 'f4'


def test_interval_pair_is_saved_together():
    valid, errors = validate_settings({'rune_interval': '10', 'rune_interval_max': '5'}, DEFAULTS)
    assert 'rune_interval_max' in errors
    assert 'rune_interval' not in valid
    assert 'rune_interval_max' not in valid


def test_fixed_interval_clears_randomized_maximum():
    previous = {**DEFAULTS, 'rune_interval_max': 15}
    valid, errors = validate_settings({'rune_interval': '7', 'rune_interval_max': ''}, previous)
    assert not errors
    assert valid == {'rune_interval': 7, 'rune_interval_max': None}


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
    assert settings.values['foods'] == [{'key': 'f9', 'region': [1, 2, 3, 4]}]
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


def test_soul_settings_are_validated_independently_of_other_edits():
    valid, errors = validate_settings({
        'rune_soul_enabled': True, 'rune_soul_minimum': '0',
        'rune_soul_mode': 'alternate', 'rune_fallback_key': ' Ctrl+F6 ',
        'rune_fallback_interval': '7', 'ring_key': 'f4',
    }, DEFAULTS)
    assert 'rune_soul_minimum' in errors
    assert 'rune_soul_minimum' not in valid
    assert valid['rune_soul_mode'] == 'alternate'
    assert valid['rune_fallback_key'] == 'Ctrl+F6'
    assert valid['rune_fallback_interval'] == 7
    assert valid['ring_key'] == 'f4'


def test_mana_mode_requires_a_real_cost_and_does_not_require_unused_fallback_cost():
    valid, errors = validate_settings({
        'rune_mana_enabled': True, 'rune_mana_cost': '', 'rune_fallback_mana_cost': '',
        'rune_soul_enabled': False, 'rune_soul_mode': 'wait',
    }, DEFAULTS)
    assert 'rune_mana_cost' in errors
    assert 'rune_fallback_mana_cost' not in errors
    assert valid['rune_fallback_mana_cost'] is None


def test_the_removed_low_soul_choice_becomes_waiting(monkeypatch):
    from src.managers import config_manager
    from src.managers.settings_manager import SettingsManager
    monkeypatch.setattr(config_manager, 'load_config', lambda: {'rune_soul_mode': 'stop'})
    assert SettingsManager().values['rune_soul_mode'] == 'wait'

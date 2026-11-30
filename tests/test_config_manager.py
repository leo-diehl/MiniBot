"""
Unit tests for config_manager.

Covers:
- loading missing config
- saving full config
- saving/loading generic values
- saving/loading regions

File I/O uses temporary paths or mocks to keep the user's settings untouched.
"""

import pytest
from unittest.mock import patch
import src.managers.config_manager as cfg


# ==================================================
# TEST 1: Missing config file
# ==================================================
def test_load_config_missing_file():
    """
    Should return empty dict when file does not exist.
    """

    with patch("os.path.exists", return_value=False):
        result = cfg.load_config()

    assert result == {}


# ==================================================
# TEST 2: save_config writes JSON
# ==================================================
def test_save_config_writes_json(tmp_path, monkeypatch):
    """
    Ensures save_config calls json.dump via file write.
    """

    import json

    path = tmp_path / "setup.json"
    monkeypatch.setattr(cfg, "SETUP_FILE", str(path))
    cfg.save_config({"test": 123})

    assert json.loads(path.read_text()) == {"test": 123}
    assert list(tmp_path.iterdir()) == [path]


# ==================================================
# TEST 3: save_value + load_value cycle
# ==================================================
def test_save_and_load_value():
    """
    Ensures generic values persist correctly.
    """

    state = {}

    def fake_load():
        return dict(state)

    def fake_save(new_data):
        state.clear()
        state.update(new_data)

    with patch("src.managers.config_manager.load_config", fake_load), \
         patch("src.managers.config_manager.save_config", fake_save):

        cfg.save_value("food_key", "F1")

        result = cfg.load_value("food_key")

    assert result == "F1"


# ==================================================
# TEST 4: save_region + load_region cycle
# ==================================================
def test_save_and_load_region():
    """
    Ensures region tuple is correctly stored and retrieved.
    """

    state = {}

    def fake_load():
        return dict(state)

    def fake_save(new_data):
        state.clear()
        state.update(new_data)

    with patch("src.managers.config_manager.load_config", fake_load), \
         patch("src.managers.config_manager.save_config", fake_save):

        cfg.save_region((10, 20, 30, 40), "test_region")

        region = cfg.load_region("test_region")

    assert region == (10, 20, 30, 40)


# ==================================================
# TEST 5: save_value override behavior
# ==================================================
def test_save_value_overwrites_existing_key():
    """
    Ensures saving a key overwrites previous value.
    """

    state = {"food_key": "OLD"}

    def fake_load():
        return dict(state)

    def fake_save(new_data):
        state.clear()
        state.update(new_data)

    with patch("src.managers.config_manager.load_config", fake_load), \
         patch("src.managers.config_manager.save_config", fake_save):

        cfg.save_value("food_key", "NEW")

        result = cfg.load_value("food_key")

    assert result == "NEW"


def test_migrate_areas_to_window_moves_regions_and_foods_once(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "SETUP_FILE", str(tmp_path / "setup.json"))
    cfg.save_config({
        "soul_region": {"left": 2394, "top": 312, "width": 30, "height": 10},
        "foods": [{"key": "F9", "region": [322, 922, 12, 8]}, {"key": "F10", "region": None}],
        "food_key": "F10",
    })

    moved = cfg.migrate_areas_to_window((0.0, 30.0))

    assert moved == {"soul_region": ((2394, 312, 30, 10), (2394, 282, 30, 10))}
    assert cfg.load_region("soul_region") == (2394, 282, 30, 10)
    data = cfg.load_config()
    assert data["foods"][0]["region"] == [322, 892, 12, 8]
    assert data["foods"][1]["region"] is None
    assert cfg.areas_in_window_space()
    # A second run must not shift the areas again.
    assert cfg.migrate_areas_to_window((0.0, 30.0)) == {}
    assert cfg.load_region("soul_region") == (2394, 282, 30, 10)


def test_screen_setups_keep_areas_per_window(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "SETUP_FILE", str(tmp_path / "setup.json"))
    big = {"width": 2560, "height": 1410, "scale": 1}
    cfg.save_config({
        "area_space": "window",
        "soul_region": {"left": 2393, "top": 281, "width": 32, "height": 11, "window": big},
        "foods": [{"key": "F9", "region": [322, 892, 12, 8], "window": big}],
    })
    assert cfg.switch_area_setup("1710x1073@2x") == "2560x1410@1x"
    data = cfg.load_config()
    assert "soul_region" not in data                      # MacBook has no soul area yet
    assert data["foods"][0]["region"] is None
    cfg.save_region((1500, 200, 64, 22), "soul_region", window={"width": 1710, "height": 1073, "scale": 2})

    assert cfg.switch_area_setup("2560x1410@1x") == "1710x1073@2x"
    assert cfg.load_region("soul_region") == (2393, 281, 32, 11)
    assert cfg.load_config()["foods"][0]["region"] == [322, 892, 12, 8]
    assert cfg.switch_area_setup("2560x1410@1x") is None   # already active
    cfg.switch_area_setup("1710x1073@2x")
    assert cfg.load_region("soul_region") == (1500, 200, 64, 22)

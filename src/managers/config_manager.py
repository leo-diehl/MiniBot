"""
Configuration file manager

"""

import json
import os
import tempfile
import threading


BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
)

SETUP_FILE = os.path.join(BASE_DIR, "setup.json")
_LOCK = threading.RLock()


def load_config():
    """
    Loads the entire JSON config.
    """

    if not os.path.exists(SETUP_FILE):
        return {}

    try:
        with open(SETUP_FILE, "r") as f:
            return json.load(f)

    except json.JSONDecodeError:
        print("[Config] Invalid JSON detected, resetting config.")
        return {}


def save_config(data):
    """
    Saves full config dictionary.
    """

    # Replace a complete file so an interrupted autosave cannot truncate settings.
    with _LOCK:
        fd, path = tempfile.mkstemp(dir=os.path.dirname(SETUP_FILE), suffix=".json")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(data, f, indent=4)
            os.replace(path, SETUP_FILE)
        finally:
            if os.path.exists(path):
                os.unlink(path)


def update_values(values):
    """Merge a settings edit without losing regions saved by a setup thread."""
    with _LOCK:
        data = load_config()
        data.update(values)
        save_config(data)


def save_region(region, key, window=None):
    """
    Save region coordinates, with the window size/scale they were picked on.
    """

    value = {
        "left": region[0],
        "top": region[1],
        "width": region[2],
        "height": region[3]
    }
    if window:
        value["window"] = window
    update_values({key: value})

    print(f"[Config] Saved region: {key}")


def load_region(key):
    """
    Load saved region.
    """

    data = load_config()

    region = data.get(key)

    if not region:
        return None

    return (
        region["left"],
        region["top"],
        region["width"],
        region["height"]
    )


def save_value(key, value):
    """
    Save any config value.
    """

    update_values({key: value})

    print(f"[Config] Saved value: {key}")


def load_value(key):
    """
    Loads hotkey.
    """

    data = load_config()

    return data.get(key)


AREA_SPACE_KEY = "area_space"


def areas_in_window_space(data=None):
    data = load_config() if data is None else data
    return data.get(AREA_SPACE_KEY) == "window"


def migrate_areas_to_window(origin):
    """One-time conversion of saved screen-point areas to window points.

    origin is the window's current top-left in screen points. Returns
    {key: (old, new)} for every converted *_region, so callers can move
    anything else bound to those coordinates (the ring reference image).
    """

    ox, oy = round(origin[0]), round(origin[1])
    moved = {}
    with _LOCK:
        data = load_config()
        if areas_in_window_space(data):
            return moved
        for key, value in data.items():
            if key.endswith("_region") and isinstance(value, dict):
                old = (value["left"], value["top"], value["width"], value["height"])
                value["left"], value["top"] = old[0] - ox, old[1] - oy
                moved[key] = (old, (value["left"], value["top"], old[2], old[3]))
        for food in data.get("foods") or []:
            region = food.get("region")
            if region:
                food["region"] = [region[0] - ox, region[1] - oy, region[2], region[3]]
        data[AREA_SPACE_KEY] = "window"
        save_config(data)
    return moved

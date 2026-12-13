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


# --- per-screen setups ------------------------------------------------------
# Areas only fit the Tibia window size and scale they were picked on. Each
# such "screen setup" keeps its own areas; the active one lives in the normal
# top-level keys so the rest of the app is unaware of setups.

ACTIVE_SETUP_KEY = "area_setup"
SETUPS_KEY = "area_setups"
AREA_KEYS = ("soul_region", "mana_region", "ring_region", "food_region",
             "boots_region", "bed_region", "capacity_region")


def area_keys(data):
    """The areas of every kind, and those of the equipment slots the user added ("slot_<id>_region")."""
    return [*AREA_KEYS, *(key for key in data if key.startswith("slot_") and key.endswith("_region"))]


def setup_name(signature):
    return f"{signature['width']}x{signature['height']}@{signature['scale']:g}x"


def _guess_active_setup(data):
    """Name the setup the current areas belong to (older configs did not say)."""
    for key in AREA_KEYS:
        if isinstance(data.get(key), dict) and data[key].get("window"):
            return setup_name(data[key]["window"])
    for food in data.get("foods") or []:
        if food.get("window"):
            return setup_name(food["window"])
    return "earlier setup"


def switch_area_setup(name):
    """Make `name` the active setup. Returns the previous name, or None if unchanged.

    The current areas are stored under the previous setup's name first, so
    switching back restores them. Areas the new setup never had are cleared:
    features then ask for them instead of reading the wrong pixels.
    """
    with _LOCK:
        data = load_config()
        active = data.get(ACTIVE_SETUP_KEY) or _guess_active_setup(data)
        if active == name:
            if data.get(ACTIVE_SETUP_KEY) != name:
                data[ACTIVE_SETUP_KEY] = name
                save_config(data)
            return None
        setups = data.setdefault(SETUPS_KEY, {})
        setups.pop(active, None)        # the last used goes last
        setups[active] = {
            "areas": {key: data[key] for key in area_keys(data) if data.get(key)},
            "foods": {food["key"]: {"region": food.get("region"), "window": food.get("window")}
                      for food in data.get("foods") or [] if food.get("key") and food.get("region")},
        }
        target = setups.get(name, {"areas": {}, "foods": {}})
        for key in area_keys(data):
            data.pop(key, None)
        data.update(target["areas"])
        for food in data.get("foods") or []:
            saved = target["foods"].get(food.get("key"), {})
            food["region"], food["window"] = saved.get("region"), saved.get("window")
        data[ACTIVE_SETUP_KEY] = name
        save_config(data)
        return active

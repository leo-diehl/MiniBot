"""Validate editable settings before saving them or using them in the bot."""

from copy import deepcopy
from src.managers import config_manager as config
from src.activity_messages import DEFAULT_MESSAGES, validate_messages
from src.flow import FlowError
from src.session_log import write_session_log
from src.routine import carry_over, check_flow, check_own, check_spells, with_blocks


DEFAULTS = {
    "food_enabled": False, "rune_enabled": False,
    "ring_enabled": False,
    "timer_enabled": False, "timer_sleep_enabled": False, "relog_enabled": False, "boots_enabled": False, "bed_training_enabled": False, "food_read_counts": False,
    "restock_enabled": False,
    "boots_swap_enabled": True, "boots_soul_wait_enabled": True, "boots_soul_target": 200,
    # What the bot runs (src/routine.py), and edits to its flow that wait for Apply while a session runs.
    "routine": None, "routine_draft": None,
    "flow": None,               # only older versions: their custom flow
    "dance_enabled": False, "chat_enabled": False,
    "dance_interval": 4, "dance_interval_max": 7,
    "chat_interval": 15, "chat_interval_max": 30,
    "chat_messages": list(DEFAULT_MESSAGES),
    "chat_text": None,          # as it was typed, with the lines that cannot be used
    "food_interval": 40, "food_interval_max": None,
    "rune_interval": 5, "rune_interval_max": None,
    "logout_timer_minutes": 60, "ring_stall_minutes": 4,
    "ring_key": "", "ring_unequip_key": "", "foods": [],
    # From here on only for settings of older versions, which carry_over() turns into a routine.
    "rune_key": "", "rune_soul_enabled": False, "rune_soul_minimum": 1, "rune_soul_resume": 100, "rune_soul_rest_enabled": True, "rune_soul_mode": "wait",
    "rune_fallback_key": "", "rune_fallback_interval": 5,
    "rune_mana_enabled": False, "rune_mana_cost": None, "rune_fallback_mana_cost": None,
}

# Names in the file. Version 2.0 kept phases without blocks under "routine"; that stays as it was, so going back works.
IN_FILE = {"routine": "routine_blocks", "routine_draft": "routine_blocks_draft"}


def positive_integer(value):
    """Reject intermediate edits, decimals, zero, and negative intervals."""
    text = str(value).strip()
    if not text.isdecimal() or int(text) <= 0:
        raise ValueError("Enter a whole number greater than 0")
    return int(text)


def validate_settings(raw, previous):
    """Return valid changes and field errors; invalid fields keep their old value."""
    valid, errors = {}, {}
    for key, value in raw.items():
        if key in DEFAULTS and isinstance(DEFAULTS[key], bool):
            valid[key] = bool(value)
        elif key in ("ring_key", "ring_unequip_key"):
            valid[key] = str(value).strip()
        elif key == "chat_text":
            valid[key] = str(value)
        elif key == "routine":
            try:
                if not isinstance(value, dict) or set(value) - {"own"} != {"spells", "flow"}:
                    raise FlowError("not a routine")
                valid[key] = deepcopy({"spells": check_spells(value["spells"]), "flow": check_flow(value["flow"]),
                                       "own": check_own(value.get("own", []))})
            except FlowError as exc:
                errors[key] = str(exc)
        elif key == "routine_draft":
            try:
                valid[key] = None if value is None else deepcopy(check_flow(value))
            except FlowError as exc:
                errors[key] = str(exc)
        elif key == "foods":
            valid[key] = deepcopy(value)
        elif key == "chat_messages":
            try:
                valid[key] = validate_messages(value)
            except ValueError as exc:
                errors[key] = str(exc)
        elif key == "ring_stall_minutes":
            try:
                valid[key] = positive_integer(value)
            except ValueError as exc:
                errors[key] = str(exc)

    for prefix in ("food", "dance", "chat"):
        low_key, high_key = f"{prefix}_interval", f"{prefix}_interval_max"
        if low_key not in raw and high_key not in raw:
            continue
        low = high = None
        try:
            low = positive_integer(raw.get(low_key, previous[low_key]))
        except ValueError as exc:
            errors[low_key] = str(exc)
        try:
            value = raw.get(high_key, previous[high_key])
            high = None if value is None or str(value).strip() == "" else positive_integer(value)
        except ValueError as exc:
            errors[high_key] = str(exc)
        if low is not None and high is not None and high < low:
            errors[high_key] = "Maximum must be at least the interval"
        # Save interval pairs together; runtime never sees an inconsistent range.
        if low_key not in errors and high_key not in errors:
            valid.update({low_key: low, high_key: high})
    return valid, errors


class SettingsManager:
    """Keep a validated snapshot, retaining legacy keys and region coordinates."""

    def __init__(self):
        saved = config.load_config()
        self.values = deepcopy(DEFAULTS)
        saved = self._with_blocks(deepcopy(saved))
        self.values.update(saved)
        if "foods" not in saved and saved.get("food_key"):
            region = saved.get("food_region")
            self.values["foods"] = [{
                "key": saved["food_key"],
                "region": [region[k] for k in ("left", "top", "width", "height")]
                if region else None,
            }]

        for number, food in enumerate(self.values["foods"], 1):
            food.setdefault("id", f"food{number}")
            food.setdefault("name", "")
        if self.values["chat_text"] is None:
            self.values["chat_text"] = "\n".join(self.values["chat_messages"])

        if self.values["rune_soul_mode"] == "stop":
            self.values["rune_soul_mode"] = "wait"      # "Stop runes and rings" no longer exists

        if self.values["routine"] is None:
            # First time with this version. The older settings stay in the file, so going back still works.
            self.values["routine"] = self._first_routine()
        self.values["routine"].setdefault("own", [])

    @staticmethod
    def _with_blocks(saved):
        """The routine of this version, or else the one of version 2.0 turned into blocks."""
        new = {name: saved.pop(in_file, None) for name, in_file in IN_FILE.items()}
        if new["routine"] is None and saved.get("routine") is not None:
            draft = saved.get("routine_draft")
            new = {"routine": {**saved["routine"], "flow": with_blocks(saved["routine"]["flow"])},
                   "routine_draft": with_blocks(draft) if draft else None}
        return {**saved, **new}

    def _first_routine(self):
        try:
            return carry_over(self.values)
        except FlowError as exc:
            write_session_log(f"The saved flow cannot be used, so the usual routine is: {exc}")
            return carry_over({**self.values, "flow": None})

    def update(self, raw):
        valid, errors = validate_settings(raw, self.values)
        changed = {k: v for k, v in valid.items() if v != self.values.get(k)}
        if changed:
            config.update_values({IN_FILE.get(name, name): value
                                  for name, value in {"routine": self.values["routine"], **changed}.items()})
            self.values.update(changed)
        return errors

    def snapshot(self):
        return deepcopy(self.values)

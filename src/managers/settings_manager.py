"""Validate editable settings before saving them or using them in the bot."""

from copy import deepcopy
from src.managers import config_manager as config
from src.activity_messages import DEFAULT_MESSAGES, validate_messages
from src.flow import FlowError, from_dict


DEFAULTS = {
    "food_enabled": False, "rune_enabled": False, "fish_enabled": False,
    "ring_enabled": False, "tab_enabled": False, "logout_enabled": False,
    "timer_enabled": False, "timer_sleep_enabled": False, "relog_enabled": False, "boots_enabled": False, "bed_training_enabled": False, "food_read_counts": False,
    "restock_enabled": False,
    "boots_swap_enabled": True, "boots_soul_wait_enabled": True, "boots_soul_target": 200,
    # The flow the bot runs instead of the cards' routine, the Flow page's (maybe unfinished)
    # draft of it, and whether the page is set to Custom. See src/flow.py for the format.
    "flow": None, "flow_draft": None, "flow_custom": False,
    "dance_enabled": False, "chat_enabled": False,
    "dance_interval": 4, "dance_interval_max": 7,
    "chat_interval": 15, "chat_interval_max": 30,
    "chat_messages": list(DEFAULT_MESSAGES),
    "food_interval": 40, "food_interval_max": None,
    "rune_interval": 5, "rune_interval_max": None,
    "tab_interval": 30, "tab_interval_max": None,
    "logout_timer_minutes": 60, "ring_stall_minutes": 4,
    "rune_key": "", "fish_key": "", "ring_key": "", "ring_unequip_key": "", "foods": [],
    "rune_soul_enabled": False, "rune_soul_minimum": 1, "rune_soul_resume": 100, "rune_soul_rest_enabled": True, "rune_soul_mode": "wait",
    "rune_fallback_key": "", "rune_fallback_interval": 5,
    "rune_mana_enabled": False, "rune_mana_cost": None, "rune_fallback_mana_cost": None,
}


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
        elif key in ("rune_key", "fish_key", "ring_key", "ring_unequip_key", "rune_fallback_key"):
            valid[key] = str(value).strip()
        elif key == "rune_soul_mode":
            if value in ("wait", "alternate", "stop"):
                valid[key] = value
            else:
                errors[key] = "Choose what to do when soul is low"
        elif key == "flow":
            try:
                if value is not None:
                    from_dict(value)
                valid[key] = deepcopy(value)
            except FlowError as exc:
                errors[key] = str(exc)
        elif key == "flow_draft":
            valid[key] = deepcopy(value)
        elif key == "foods":
            valid[key] = deepcopy(value)
        elif key == "chat_messages":
            try:
                valid[key] = validate_messages(value)
            except ValueError as exc:
                errors[key] = str(exc)
        elif key in ("rune_mana_cost", "rune_fallback_mana_cost"):
            mana_on = raw.get("rune_mana_enabled", previous["rune_mana_enabled"])
            alternate = raw.get("rune_soul_mode", previous["rune_soul_mode"]) == "alternate"
            required = mana_on and (key == "rune_mana_cost" or (alternate and raw.get("rune_soul_enabled", previous["rune_soul_enabled"])))
            if not required and (value is None or str(value).strip() == ""):
                valid[key] = None
            else:
                try:
                    valid[key] = positive_integer(value)
                except ValueError as exc:
                    errors[key] = str(exc)
        elif key in ("logout_timer_minutes", "rune_soul_minimum", "rune_soul_resume", "rune_fallback_interval", "ring_stall_minutes",
                     "boots_soul_target"):
            try:
                valid[key] = positive_integer(value)
            except ValueError as exc:
                errors[key] = str(exc)

    for prefix in ("food", "rune", "tab", "dance", "chat"):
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
        self.values.update(saved)
        if "foods" not in saved and saved.get("food_key"):
            region = saved.get("food_region")
            self.values["foods"] = [{
                "key": saved["food_key"],
                "region": [region[k] for k in ("left", "top", "width", "height")]
                if region else None,
            }]

        if self.values["flow"] is not None and self.values["flow_draft"] is None:
            # Written into setup.json by hand: show it on the Flow page.
            self.values.update(flow_custom=True, flow_draft=deepcopy(self.values["flow"]))

    def update(self, raw):
        valid, errors = validate_settings(raw, self.values)
        changed = {k: v for k, v in valid.items() if v != self.values.get(k)}
        if changed:
            config.update_values(changed)
            self.values.update(changed)
        return errors

    def snapshot(self):
        return deepcopy(self.values)

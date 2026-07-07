"""settings — persisted GUI settings (settings.json).

Curated config overrides plus GUI ui-state (last-used port/baud/mode/viewer,
active template names). Loaded over crsf_tx.config at startup; written by the
GUI whenever the user changes something. The curated split (what is tunable
here vs. code-only) is defined in the ctlGUI spec.
"""

import json
import os
import sys

from . import config

SETTINGS_PATH = "settings.json"

TUNABLE_KEYS = (
    # sticks & rates
    "THROTTLE_STEP_PER_SEC", "STICK_RAMP_UP_PER_SEC", "STICK_RAMP_DOWN_PER_SEC",
    "STICK_DEFLECTION", "GAMEPAD_DEADZONE",
    # safety
    "REQUIRE_LINK_FOR_ARM", "MAX_HOLD_S", "LINK_STALE_TIMEOUT_S",
    # connection
    "ENABLE_ESP32_RESET", "DEFAULT_RUN_RATE_HZ",
    # video
    "ENABLE_VIEWER", "STREAM_URL", "OPENHD_ENABLED", "OPENHD_GROUND_IP",
    "STREAM_DISPLAY_WIDTH", "STREAM_DISPLAY_HEIGHT",
)

UI_KEYS = (
    "last_port", "last_baud", "last_mode", "last_viewer_source",
    "last_viewer_kind",
    "active_keyboard_template", "active_gamepad_template", "debug_panel_open",
)

# Pristine config values, captured at import — used by "Reset to defaults".
DEFAULTS = {k: getattr(config, k) for k in TUNABLE_KEYS}


def _valid_tunable(key, value):
    if key == "OPENHD_GROUND_IP":
        return value is None or isinstance(value, str)
    default = DEFAULTS[key]
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, (int, float)):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, str)


def load(path=SETTINGS_PATH):
    """Read and validate settings. Returns {} if missing/unreadable."""
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r") as f:
            raw = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        sys.stderr.write(f"[settings] error reading {path}: {e}\n")
        return {}
    if not isinstance(raw, dict):
        sys.stderr.write(f"[settings] {path}: expected a JSON object\n")
        return {}
    out = {}
    for key, value in raw.items():
        if key in TUNABLE_KEYS:
            if _valid_tunable(key, value):
                out[key] = value
            else:
                sys.stderr.write(
                    f"[settings] ignoring {key}: invalid value {value!r}\n")
        elif key in UI_KEYS:
            out[key] = value
        else:
            sys.stderr.write(f"[settings] ignoring unknown key {key!r}\n")
    return out


def apply(data):
    """Set config attributes from validated settings. Returns applied keys."""
    applied = []
    for key in TUNABLE_KEYS:
        if key in data:
            setattr(config, key, data[key])
            applied.append(key)
    return applied


def save(data, path=SETTINGS_PATH):
    """Write settings to disk. Returns False (and warns) on failure."""
    try:
        with open(path, "w") as f:
            json.dump(data, f, indent=2)
        return True
    except OSError as e:
        sys.stderr.write(f"[settings] error writing {path}: {e}\n")
        return False

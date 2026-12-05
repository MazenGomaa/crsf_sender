"""templates — keymap template store for keyboard and gamepad.

A template is either the built-in default ("Default Mode 2"), a user profile
saved under keymaps/<kind>/<name>.json, or the legacy root-level
keybindings.json / gamepad_mapping.json shown as "Custom (legacy)".
Profile files use the exact schemas config.load_keybindings /
config.load_gamepad_mapping validate, so loading reuses those functions.
"""

import json
import os
import re

from .. import config

BUILTIN = "Default Mode 2"
LEGACY = "Custom (legacy)"
KEYBOARD = "keyboard"
GAMEPAD = "gamepad"

_LEGACY_FILES = {KEYBOARD: "keybindings.json", GAMEPAD: "gamepad_mapping.json"}
_NAME_RE = re.compile(r"^[\w][\w \-]{0,40}$")


def _dir(kind, base_dir):
    return os.path.join(base_dir, kind)


def is_builtin(name):
    return name in (BUILTIN, LEGACY)


def list_templates(kind, base_dir="keymaps"):
    """Built-in first, then saved profiles (sorted), then legacy if present."""
    names = [BUILTIN]
    d = _dir(kind, base_dir)
    if os.path.isdir(d):
        names += sorted(os.path.splitext(f)[0] for f in os.listdir(d)
                        if f.endswith(".json"))
    if os.path.isfile(_LEGACY_FILES[kind]):
        names.append(LEGACY)
    return names


def load_template(kind, name, base_dir="keymaps"):
    """Load one template. Keyboard -> bindings dict; gamepad -> mapping dict.
    Returns None if the profile file is missing or has no valid entries."""
    if name == BUILTIN:
        if kind == KEYBOARD:
            return dict(config.DEFAULT_KEY_BINDINGS)
        return {"axes": {k: dict(v) for k, v in config.DEFAULT_GAMEPAD_AXIS_MAP.items()},
                "buttons": dict(config.DEFAULT_GAMEPAD_BUTTON_MAP),
                "deadzone": config.DEFAULT_GAMEPAD_DEADZONE}
    if name == LEGACY:
        path = _LEGACY_FILES[kind]
    else:
        path = os.path.join(_dir(kind, base_dir), name + ".json")
    if kind == KEYBOARD:
        return config.load_keybindings(path)
    return config.load_gamepad_mapping(path)


def save_template(kind, name, data, base_dir="keymaps"):
    """Save a profile. Raises ValueError for read-only or invalid names."""
    if is_builtin(name):
        raise ValueError(f"'{name}' is read-only — pick another name")
    if not _NAME_RE.match(name):
        raise ValueError(f"invalid template name: {name!r} "
                         "(letters, digits, spaces, - and _ only)")
    d = _dir(kind, base_dir)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, name + ".json")
    payload = bindings_to_json(data) if kind == KEYBOARD else gamepad_to_json(data)
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)
    return path


def bindings_to_json(bindings):
    """Keyboard bindings dict -> JSON-serializable (tuples become lists)."""
    return {key: list(action) for key, action in bindings.items()}


def gamepad_to_json(mapping):
    """Gamepad mapping dict -> JSON-serializable (int keys become strings)."""
    return {"deadzone": mapping.get("deadzone", config.DEFAULT_GAMEPAD_DEADZONE),
            "axes": {str(i): dict(v) for i, v in mapping.get("axes", {}).items()},
            "buttons": {str(i): list(a) for i, a in mapping.get("buttons", {}).items()}}


def apply_keyboard(bindings):
    """Make `bindings` the live keyboard map (recomputes derived channel sets).
    The caller is responsible for the clear-held/center-axes safety routine."""
    config.KEY_BINDINGS = dict(bindings)
    config._recompute_derived()


def apply_gamepad(mapping):
    """Make `mapping` the live gamepad map. A running GamepadPoller keeps its
    old maps until the next connect (it copies them at start)."""
    if mapping.get("axes"):
        config.GAMEPAD_AXIS_MAP = mapping["axes"]
    if mapping.get("buttons"):
        config.GAMEPAD_BUTTON_MAP = mapping["buttons"]
    config.GAMEPAD_DEADZONE = mapping.get("deadzone", config.GAMEPAD_DEADZONE)

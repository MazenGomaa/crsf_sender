"""key_capture — Qt key events to binding names, plus the flight key mixin.

The name strings match pynput's (config.KEY_BINDINGS keys) so keymap profiles
stay portable with the CLI on master. Unlike the original GUI's hardcoded table, this
maps dynamically: any printable key via event.text(), specials via SPECIAL_KEYS
— required because ctlGUI users can bind arbitrary keys in the editor.
"""

from PySide6.QtCore import Qt

from .. import config
from ..control import dispatch_action

SPECIAL_KEYS = {
    Qt.Key_Left: "left", Qt.Key_Right: "right",
    Qt.Key_Up: "up", Qt.Key_Down: "down",
    Qt.Key_Space: "space", Qt.Key_Escape: "esc", Qt.Key_Tab: "tab",
    Qt.Key_Return: "enter", Qt.Key_Enter: "enter",
    Qt.Key_Backspace: "backspace", Qt.Key_Delete: "delete",
    Qt.Key_Insert: "insert", Qt.Key_Home: "home", Qt.Key_End: "end",
    Qt.Key_PageUp: "page_up", Qt.Key_PageDown: "page_down",
    Qt.Key_Shift: "shift", Qt.Key_Control: "ctrl", Qt.Key_Alt: "alt",
}
SPECIAL_KEYS.update({getattr(Qt, f"Key_F{i}"): f"f{i}" for i in range(1, 13)})

KEY_DISPLAY = {
    "left": "←", "right": "→", "up": "↑", "down": "↓",
    "esc": "Esc", "space": "Space", "tab": "Tab", "enter": "Enter",
    "shift": "Shift", "ctrl": "Ctrl", "alt": "Alt",
}

_AXIS_KINDS = ("axis_hold", "axis_ramp", "axis_ramp_center")


def qt_event_to_name(event):
    """Normalize a Qt key event to a pynput-style name, or None."""
    key = event.key()
    if key in SPECIAL_KEYS:
        return SPECIAL_KEYS[key]
    text = event.text()
    if text and text.strip():
        return text.lower()
    return None


def display_name(name):
    """Human-readable form of a binding name for labels and buttons."""
    if name in KEY_DISPLAY:
        return KEY_DISPLAY[name]
    return name.upper() if len(name) == 1 else name


def channel_bindings(key_bindings, axis_map, button_map):
    """Reverse map: channel -> {"keyboard": "W/S", "gamepad": "A1/B0"}.
    Feeds the Flight tab's per-channel binding labels."""
    acc = {}

    def slot(ch):
        return acc.setdefault(ch, {"keyboard": [], "gamepad": []})

    for key, action in key_bindings.items():
        if action[0] == "quit":
            continue
        slot(action[1])["keyboard"].append(display_name(key))
    for idx, cfg in axis_map.items():
        slot(cfg["channel"])["gamepad"].append(f"A{idx}")
    for idx, action in button_map.items():
        if action[0] == "quit":
            continue
        slot(action[1])["gamepad"].append(f"B{idx}")

    return {ch: {"keyboard": "/".join(v["keyboard"]),
                 "gamepad": "/".join(v["gamepad"])}
            for ch, v in acc.items()}


def focus_loss_actions(state):
    """Safety response to focus loss / tab switch / template apply:
    clear all held keys, center hold-axes, leave throttle unchanged.
    (axis_ramp_center channels ramp back on their own once un-held.)"""
    with state.lock:
        state.held.clear()
    for ch in config.ALL_AXIS_HOLD_CHANNELS:
        state.set_us(ch, 1500)


class FlightKeyMixin:
    """Mixed into MainWindow: drives ChannelState from Qt key events while
    active, with the focus-loss failsafe. Host may define _on_focus_lost(bool)
    to show/hide a banner."""

    def _init_flight_keys(self, state, monitor):
        self._fk_state = state
        self._fk_monitor = monitor
        self._fk_active = False

    def _set_flight_keys_active(self, active):
        # Deactivating (tab switch, disconnect) is a safety event.
        if self._fk_active and not active and self._fk_state is not None:
            focus_loss_actions(self._fk_state)
        self._fk_active = bool(active)

    def keyPressEvent(self, event):
        if not self._fk_active or event.isAutoRepeat():
            return super().keyPressEvent(event)
        name = qt_event_to_name(event)
        if name is None or name not in config.KEY_BINDINGS:
            return super().keyPressEvent(event)
        action = config.KEY_BINDINGS[name]
        kind = action[0]
        if kind == "quit":
            self.close()          # must run closeEvent cleanup
            event.accept()
            return
        if kind in _AXIS_KINDS:
            self._fk_state.add_held(name, action)
            event.accept()
            return
        dispatch_action(action, self._fk_state, self._fk_monitor)
        event.accept()

    def keyReleaseEvent(self, event):
        if not self._fk_active or event.isAutoRepeat():
            return super().keyReleaseEvent(event)
        name = qt_event_to_name(event)
        action = config.KEY_BINDINGS.get(name) if name else None
        if action and action[0] in _AXIS_KINDS:
            self._fk_state.remove_held(name)
            event.accept()
            return
        super().keyReleaseEvent(event)

    def focusOutEvent(self, event):
        if self._fk_active and self._fk_state is not None:
            focus_loss_actions(self._fk_state)
            if hasattr(self, "_on_focus_lost"):
                self._on_focus_lost(True)
        super().focusOutEvent(event)

    def focusInEvent(self, event):
        if hasattr(self, "_on_focus_lost"):
            self._on_focus_lost(False)
        super().focusInEvent(event)

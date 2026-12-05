"""Dynamic Qt key normalization and the channel->bindings reverse map."""

from PySide6.QtCore import Qt

from crsf_tx.gui.key_capture import (
    qt_event_to_name, display_name, channel_bindings, SPECIAL_KEYS,
)


class FakeEvent:
    def __init__(self, key, text=""):
        self._key = key
        self._text = text

    def key(self):
        return self._key

    def text(self):
        return self._text


def test_special_keys_use_pynput_names():
    assert qt_event_to_name(FakeEvent(Qt.Key_Left)) == "left"
    assert qt_event_to_name(FakeEvent(Qt.Key_Space, " ")) == "space"
    assert qt_event_to_name(FakeEvent(Qt.Key_Escape)) == "esc"
    assert qt_event_to_name(FakeEvent(Qt.Key_F5)) == "f5"
    assert qt_event_to_name(FakeEvent(Qt.Key_Shift)) == "shift"


def test_printable_keys_lowercased():
    assert qt_event_to_name(FakeEvent(Qt.Key_W, "W")) == "w"
    assert qt_event_to_name(FakeEvent(Qt.Key_3, "3")) == "3"


def test_unmappable_key_returns_none():
    assert qt_event_to_name(FakeEvent(Qt.Key_Meta, "")) is None


def test_display_name():
    assert display_name("left") == "←"
    assert display_name("w") == "W"
    assert display_name("f5") == "f5"


def test_channel_bindings_reverse_map():
    kb = {"w": ("axis_ramp", 3, 2000), "s": ("axis_ramp", 3, 1000),
          "1": ("set", 5, 1000), "esc": ("quit",)}
    axes = {1: {"channel": 3, "type": "ramp", "invert": True}}
    buttons = {0: ("set", 5, 1000), 10: ("quit",)}
    out = channel_bindings(kb, axes, buttons)
    assert out[3]["keyboard"] == "W/S"
    assert out[3]["gamepad"] == "A1"
    assert out[5]["keyboard"] == "1"
    assert out[5]["gamepad"] == "B0"
    assert all(ch != "quit" for ch in out)  # quit rows contribute nothing

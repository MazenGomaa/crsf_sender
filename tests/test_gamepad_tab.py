"""Gamepad map editor — populate/collect roundtrip, deadzone sync."""

from crsf_tx import config
from crsf_tx.gui.gamepad_tab import GamepadTab


def _default_mapping():
    return {"axes": {k: dict(v) for k, v in config.DEFAULT_GAMEPAD_AXIS_MAP.items()},
            "buttons": dict(config.DEFAULT_GAMEPAD_BUTTON_MAP),
            "deadzone": config.DEFAULT_GAMEPAD_DEADZONE}


def test_populate_collect_roundtrip(qapp):
    tab = GamepadTab()
    tab._populate(_default_mapping())
    out = tab.collect_mapping()
    assert out["axes"] == config.DEFAULT_GAMEPAD_AXIS_MAP
    assert out["buttons"] == config.DEFAULT_GAMEPAD_BUTTON_MAP
    assert out["deadzone"] == config.DEFAULT_GAMEPAD_DEADZONE


def test_deadzone_edit_updates_config_and_emits(qapp, monkeypatch):
    monkeypatch.setattr(config, "GAMEPAD_DEADZONE", 0.05)
    tab = GamepadTab()
    values = []
    tab.deadzone_changed.connect(values.append)
    tab._deadzone.setValue(0.25)
    assert config.GAMEPAD_DEADZONE == 0.25
    assert values == [0.25]


def test_set_deadzone_silently(qapp):
    tab = GamepadTab()
    values = []
    tab.deadzone_changed.connect(values.append)
    tab.set_deadzone_silently(0.30)
    assert values == []
    assert tab._deadzone.value() == 0.30

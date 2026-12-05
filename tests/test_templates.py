"""Keymap template store — builtins, saved profiles, legacy import."""

import pytest

from crsf_tx import config
from crsf_tx.gui import templates


def test_builtin_is_first_and_loadable(tmp_path):
    base = str(tmp_path / "keymaps")
    names = templates.list_templates(templates.KEYBOARD, base_dir=base)
    assert names[0] == templates.BUILTIN
    data = templates.load_template(templates.KEYBOARD, templates.BUILTIN, base_dir=base)
    assert data == config.DEFAULT_KEY_BINDINGS


def test_builtin_gamepad_loadable(tmp_path):
    data = templates.load_template(templates.GAMEPAD, templates.BUILTIN,
                                   base_dir=str(tmp_path))
    assert data["axes"] == config.DEFAULT_GAMEPAD_AXIS_MAP
    assert data["buttons"] == config.DEFAULT_GAMEPAD_BUTTON_MAP
    assert data["deadzone"] == config.DEFAULT_GAMEPAD_DEADZONE


def test_save_and_reload_keyboard_profile(tmp_path):
    base = str(tmp_path / "keymaps")
    bindings = {"w": ("axis_ramp", 3, 2000), "esc": ("quit",)}
    path = templates.save_template(templates.KEYBOARD, "racing", bindings, base_dir=base)
    assert path.endswith("racing.json")
    assert "racing" in templates.list_templates(templates.KEYBOARD, base_dir=base)
    loaded = templates.load_template(templates.KEYBOARD, "racing", base_dir=base)
    assert loaded == bindings


def test_save_and_reload_gamepad_profile(tmp_path):
    base = str(tmp_path / "keymaps")
    mapping = {"axes": {0: {"channel": 4, "type": "proportional", "invert": False}},
               "buttons": {1: ("set", 5, 2000)},
               "deadzone": 0.1}
    templates.save_template(templates.GAMEPAD, "myPad", mapping, base_dir=base)
    loaded = templates.load_template(templates.GAMEPAD, "myPad", base_dir=base)
    assert loaded["axes"] == mapping["axes"]
    assert loaded["buttons"] == mapping["buttons"]
    assert loaded["deadzone"] == pytest.approx(0.1)


def test_builtin_names_are_read_only(tmp_path):
    with pytest.raises(ValueError):
        templates.save_template(templates.KEYBOARD, templates.BUILTIN, {},
                                base_dir=str(tmp_path))
    with pytest.raises(ValueError):
        templates.save_template(templates.KEYBOARD, templates.LEGACY, {},
                                base_dir=str(tmp_path))


def test_bad_template_name_rejected(tmp_path):
    with pytest.raises(ValueError):
        templates.save_template(templates.KEYBOARD, "../evil",
                                {"w": ("axis_ramp", 3, 2000)},
                                base_dir=str(tmp_path))


def test_apply_keyboard_recomputes_derived(monkeypatch):
    monkeypatch.setattr(config, "KEY_BINDINGS", dict(config.DEFAULT_KEY_BINDINGS))
    templates.apply_keyboard({"j": ("axis_hold", 1, 1000), "esc": ("quit",)})
    assert config.KEY_BINDINGS["j"] == ("axis_hold", 1, 1000)
    assert config.ALL_AXIS_HOLD_CHANNELS == frozenset({1})
    # restore defaults for other tests
    templates.apply_keyboard(dict(config.DEFAULT_KEY_BINDINGS))

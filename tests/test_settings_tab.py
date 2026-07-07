"""Settings tab — live apply to config, signals, reset to defaults."""

from crsf_tx import config, settings
from crsf_tx.gui.settings_tab import SettingsTab


def test_edit_applies_to_config_and_emits(qapp, monkeypatch):
    monkeypatch.setattr(config, "THROTTLE_STEP_PER_SEC", 1500)
    tab = SettingsTab()
    events = []
    tab.changed.connect(lambda k, v: events.append((k, v)))
    tab._widgets["THROTTLE_STEP_PER_SEC"].setValue(900)
    assert config.THROTTLE_STEP_PER_SEC == 900
    assert ("THROTTLE_STEP_PER_SEC", 900) in events


def test_bool_toggle(qapp, monkeypatch):
    monkeypatch.setattr(config, "REQUIRE_LINK_FOR_ARM", True)
    tab = SettingsTab()
    tab._widgets["REQUIRE_LINK_FOR_ARM"].setChecked(False)
    assert config.REQUIRE_LINK_FOR_ARM is False


def test_update_widget_does_not_reemit(qapp, monkeypatch):
    monkeypatch.setattr(config, "GAMEPAD_DEADZONE", 0.05)
    tab = SettingsTab()
    events = []
    tab.changed.connect(lambda k, v: events.append(k))
    tab.update_widget("GAMEPAD_DEADZONE", 0.20)
    assert events == []
    assert tab._widgets["GAMEPAD_DEADZONE"].value() == 0.20


def test_reset_group_restores_defaults(qapp, monkeypatch):
    monkeypatch.setattr(config, "THROTTLE_STEP_PER_SEC", 1500)
    tab = SettingsTab()
    tab._widgets["THROTTLE_STEP_PER_SEC"].setValue(700)
    tab._reset_keys(["THROTTLE_STEP_PER_SEC"])
    assert config.THROTTLE_STEP_PER_SEC == settings.DEFAULTS["THROTTLE_STEP_PER_SEC"]

"""settings.json load/apply/save."""

import json

from crsf_tx import config, settings


def test_load_missing_file_returns_empty(tmp_path):
    assert settings.load(str(tmp_path / "nope.json")) == {}


def test_load_invalid_json_returns_empty(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text("{not json")
    assert settings.load(str(p)) == {}


def test_roundtrip_and_apply(tmp_path, monkeypatch):
    p = str(tmp_path / "settings.json")
    data = {"THROTTLE_STEP_PER_SEC": 900, "REQUIRE_LINK_FOR_ARM": False,
            "last_port": "COM7"}
    assert settings.save(data, p) is True
    loaded = settings.load(p)
    assert loaded == data
    monkeypatch.setattr(config, "THROTTLE_STEP_PER_SEC", 1500)
    monkeypatch.setattr(config, "REQUIRE_LINK_FOR_ARM", True)
    applied = settings.apply(loaded)
    assert set(applied) == {"THROTTLE_STEP_PER_SEC", "REQUIRE_LINK_FOR_ARM"}
    assert config.THROTTLE_STEP_PER_SEC == 900
    assert config.REQUIRE_LINK_FOR_ARM is False


def test_unknown_and_wrong_type_keys_dropped(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({
        "NOT_A_KEY": 1,
        "THROTTLE_STEP_PER_SEC": "fast",     # wrong type
        "REQUIRE_LINK_FOR_ARM": 1,           # int is not bool
        "STICK_DEFLECTION": 500,             # valid
    }))
    assert settings.load(str(p)) == {"STICK_DEFLECTION": 500}


def test_openhd_ground_ip_accepts_none_and_str(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({"OPENHD_GROUND_IP": None}))
    assert settings.load(str(p)) == {"OPENHD_GROUND_IP": None}
    p.write_text(json.dumps({"OPENHD_GROUND_IP": "192.168.2.1"}))
    assert settings.load(str(p)) == {"OPENHD_GROUND_IP": "192.168.2.1"}


def test_defaults_snapshot_matches_config_names():
    for key in settings.TUNABLE_KEYS:
        assert key in settings.DEFAULTS
        assert hasattr(config, key)

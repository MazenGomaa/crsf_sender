"""Tests for gamepad mapping loader — load, validate, fallback."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crsf_tx import config


def test_gamepad_mapping_load_valid():
    """Valid JSON file should override default mappings."""
    mapping = {
        "axes": {
            "0": {"channel": 1, "type": "proportional"},
            "1": {"channel": 3, "type": "ramp", "invert": True},
        },
        "buttons": {
            "0": ["set", 5, 1000],
            "1": ["quit"],
        },
        "deadzone": 0.10,
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(mapping, f)
        path = f.name
    try:
        result = config.load_gamepad_mapping(path)
        assert result is not None
        assert 0 in result["axes"]
        assert result["axes"][0]["channel"] == 1
        assert result["axes"][0]["type"] == "proportional"
        assert result["axes"][1]["invert"] is True
        assert result["buttons"][0] == ("set", 5, 1000)
        assert result["buttons"][1] == ("quit",)
        assert result["deadzone"] == 0.10
    finally:
        os.unlink(path)


def test_gamepad_mapping_invalid_json_falls_back(capsys):
    """Malformed JSON should print warning and return None."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        f.write("{bad json!!!")
        path = f.name
    try:
        result = config.load_gamepad_mapping(path)
        assert result is None
        captured = capsys.readouterr()
        assert "error" in captured.err.lower()
    finally:
        os.unlink(path)


def test_gamepad_mapping_missing_file():
    """Non-existent file should return None."""
    result = config.load_gamepad_mapping("/nonexistent/gamepad_mapping.json")
    assert result is None


def test_gamepad_mapping_rejects_bad_axis(capsys):
    """Invalid axis entries should be rejected with warnings."""
    mapping = {
        "axes": {
            "0": {"channel": 99, "type": "proportional"},
            "1": {"channel": 3, "type": "invalid_type"},
            "2": {"channel": 1, "type": "proportional"},
        },
        "buttons": {},
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(mapping, f)
        path = f.name
    try:
        result = config.load_gamepad_mapping(path)
        assert result is not None
        assert 0 not in result["axes"]
        assert 1 not in result["axes"]
        assert 2 in result["axes"]
        captured = capsys.readouterr()
        assert "channel must be int 1-16" in captured.err
        assert "invalid_type" in captured.err
    finally:
        os.unlink(path)


def test_gamepad_mapping_rejects_axis_actions_on_buttons(capsys):
    """Axis action types should be rejected for buttons."""
    mapping = {
        "axes": {},
        "buttons": {
            "0": ["set", 5, 1000],
            "1": ["axis_ramp_center", 1, 2000],
            "2": ["axis_hold", 2, 1000],
        },
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(mapping, f)
        path = f.name
    try:
        result = config.load_gamepad_mapping(path)
        assert result is not None
        assert 0 in result["buttons"]
        assert 1 not in result["buttons"]
        assert 2 not in result["buttons"]
        captured = capsys.readouterr()
        assert "axis_ramp_center" in captured.err
        assert "axis_hold" in captured.err
    finally:
        os.unlink(path)


def test_gamepad_mapping_all_channels():
    """All channels 1-16 should be addressable in axis mappings."""
    mapping = {
        "axes": {
            "0": {"channel": 13, "type": "proportional"},
            "1": {"channel": 16, "type": "ramp", "invert": False},
        },
        "buttons": {
            "0": ["set", 14, 2000],
            "1": ["set", 15, 1500],
        },
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(mapping, f)
        path = f.name
    try:
        result = config.load_gamepad_mapping(path)
        assert result is not None
        assert result["axes"][0]["channel"] == 13
        assert result["axes"][1]["channel"] == 16
        assert result["buttons"][0] == ("set", 14, 2000)
        assert result["buttons"][1] == ("set", 15, 1500)
    finally:
        os.unlink(path)

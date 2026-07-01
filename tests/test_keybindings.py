"""Tests for JSON key bindings loader — load, validate, fallback."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crsf_tx import config


def _write_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f)


def test_keybindings_load_valid_json():
    """Valid JSON file should override default bindings."""
    bindings = {
        "x": ["set", 5, 2000],
        "z": ["axis_ramp_center", 1, 1000],
        "esc": ["quit"],
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(bindings, f)
        path = f.name
    try:
        result = config.load_keybindings(path)
        assert "x" in result
        assert result["x"] == ("set", 5, 2000)
        assert result["z"] == ("axis_ramp_center", 1, 1000)
        assert result["esc"] == ("quit",)
    finally:
        os.unlink(path)


def test_keybindings_invalid_json_falls_back(capsys):
    """Malformed JSON should print warning and return None."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        f.write("{bad json!!!")
        path = f.name
    try:
        result = config.load_keybindings(path)
        assert result is None
        captured = capsys.readouterr()
        assert "warning" in captured.err.lower() or "error" in captured.err.lower()
    finally:
        os.unlink(path)


def test_keybindings_partial_invalid_entries(capsys):
    """Invalid entries rejected, valid entries kept."""
    bindings = {
        "x": ["set", 5, 2000],
        "y": ["bogus_action", 1, 1000],
        "z": ["set", 99, 2000],
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(bindings, f)
        path = f.name
    try:
        result = config.load_keybindings(path)
        assert "x" in result
        assert "y" not in result
        assert "z" not in result
        captured = capsys.readouterr()
        assert "bogus_action" in captured.err
    finally:
        os.unlink(path)


def test_keybindings_missing_file_returns_none():
    """Non-existent file should return None (defaults used silently)."""
    result = config.load_keybindings("/nonexistent/path/keybindings.json")
    assert result is None


def test_keybindings_all_channels_addressable():
    """Binding to channels 13-16 should be accepted."""
    bindings = {
        "g": ["set", 13, 2000],
        "h": ["toggle", 14, 1000, 2000],
        "j": ["axis_ramp_center", 15, 2000],
        "k": ["set", 16, 1500],
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(bindings, f)
        path = f.name
    try:
        result = config.load_keybindings(path)
        assert len(result) == 4
        assert result["g"] == ("set", 13, 2000)
        assert result["j"] == ("axis_ramp_center", 15, 2000)
    finally:
        os.unlink(path)


def test_derived_constants_recomputed():
    """ALL_AXIS_RAMP_CENTER_CHANNELS should reflect the loaded bindings."""
    original_bindings = dict(config.KEY_BINDINGS)
    original_ramp_center = config.ALL_AXIS_RAMP_CENTER_CHANNELS
    original_hold = config.ALL_AXIS_HOLD_CHANNELS
    try:
        config.KEY_BINDINGS = {
            "x": ("axis_ramp_center", 10, 2000),
            "y": ("axis_hold", 11, 1000),
        }
        config._recompute_derived()
        assert 10 in config.ALL_AXIS_RAMP_CENTER_CHANNELS
        assert 11 in config.ALL_AXIS_HOLD_CHANNELS
        assert 1 not in config.ALL_AXIS_RAMP_CENTER_CHANNELS
    finally:
        config.KEY_BINDINGS = original_bindings
        config.ALL_AXIS_RAMP_CENTER_CHANNELS = original_ramp_center
        config.ALL_AXIS_HOLD_CHANNELS = original_hold

"""Keyboard map editor — populate/collect roundtrip and validation."""

from crsf_tx import config
from crsf_tx.gui.keymap_tab import KeymapTab


def test_populate_collect_roundtrip(qapp):
    tab = KeymapTab()
    tab._populate(config.DEFAULT_KEY_BINDINGS)
    assert tab.collect_bindings() == config.DEFAULT_KEY_BINDINGS


def test_rows_without_key_are_skipped(qapp):
    tab = KeymapTab()
    tab._populate({"w": ("axis_ramp", 3, 2000)})
    tab._append_row("", ("set", 5, 1000))   # what [Add keymap] creates
    assert tab.collect_bindings() == {"w": ("axis_ramp", 3, 2000)}


def test_collect_builds_correct_action_shapes(qapp):
    tab = KeymapTab()
    tab._populate({
        "b": ("toggle", 7, 1000, 2000),
        "space": ("center", 3),
        "esc": ("quit",),
        "1": ("set", 5, 1000),
    })
    out = tab.collect_bindings()
    assert out["b"] == ("toggle", 7, 1000, 2000)
    assert out["space"] == ("center", 3)
    assert out["esc"] == ("quit",)
    assert out["1"] == ("set", 5, 1000)

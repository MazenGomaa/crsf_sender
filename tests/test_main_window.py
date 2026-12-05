"""MainWindow — construction, state machine defaults, key-capture gating."""

import serial.tools.list_ports
from PySide6.QtCore import Qt


def test_constructs_in_setup_state(qapp, monkeypatch):
    monkeypatch.setattr(serial.tools.list_ports, "comports", lambda: [])
    from crsf_tx.gui.main_window import MainWindow
    win = MainWindow({})
    assert win._gui_state == "SETUP"
    assert win._connect_btn.text() == "Connect"
    assert win._fk_active is False
    win.close()


def test_flight_keys_not_stolen_by_focusable_widgets(qapp, monkeypatch):
    """Arrow keys must reach keyPressEvent, not switch tabs; Space must never
    click a focused toolbar button mid-flight (regression: arrows switched
    tabs after connecting)."""
    monkeypatch.setattr(serial.tools.list_ports, "comports", lambda: [])
    from crsf_tx.gui.main_window import MainWindow
    win = MainWindow({})
    assert win._tabs.tabBar().focusPolicy() == Qt.NoFocus
    assert win._connect_btn.focusPolicy() == Qt.NoFocus
    assert win._reopen_btn.focusPolicy() == Qt.NoFocus
    assert win._debug_check.focusPolicy() == Qt.NoFocus
    win.close()


def test_restores_last_used_ui_state(qapp, monkeypatch):
    monkeypatch.setattr(serial.tools.list_ports, "comports", lambda: [])
    from crsf_tx.gui.main_window import MainWindow
    win = MainWindow({"last_baud": 400000, "last_mode": "gamepad",
                      "debug_panel_open": True})
    assert win._baud_combo.currentText() == "400000"
    assert win._current_mode() == "gamepad"
    assert win._debug_check.isChecked()
    win.close()

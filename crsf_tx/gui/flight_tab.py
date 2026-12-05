"""flight_tab — live channel bars with per-channel bindings and telemetry.

Read-only view: a 30 Hz timer in MainWindow calls update_display() with the
latest ChannelState snapshot; nothing here ever writes to control state.
"""

import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QLabel, QProgressBar, QGridLayout, QVBoxLayout,
    QScrollArea, QFrame,
)

from .. import config
from ..crsf_protocol import crsf_to_us
from .key_capture import channel_bindings

CHANNEL_LABELS = {
    1: "Roll", 2: "Pitch", 3: "Throttle", 4: "Yaw",
    5: "Arm (AUX1)", 6: "AUX2", 7: "AUX3", 8: "AUX4",
    9: "AUX5", 10: "AUX6", 11: "AUX7", 12: "AUX8",
    13: "AUX9", 14: "AUX10", 15: "AUX11", 16: "AUX12",
}

# Same palette as the original GUI's channel_bars.py: primary sticks get their own
# color, every AUX channel shares purple.
CHANNEL_COLORS = {
    1: "#e74c3c",   # Roll
    2: "#2ecc71",   # Pitch
    3: "#e67e22",   # Throttle
    4: "#3498db",   # Yaw
}
AUX_COLOR = "#9b59b6"

_HEADERS = ("Channel", "Bar", "Value", "Keyboard", "Gamepad")


def channels_to_show(key_bindings, axis_map, button_map):
    """CH1-12 always; higher channels only when some binding targets them."""
    chans = set(range(1, 13))
    for action in key_bindings.values():
        if action[0] != "quit":
            chans.add(action[1])
    for cfg in axis_map.values():
        chans.add(cfg["channel"])
    for action in button_map.values():
        if action[0] != "quit":
            chans.add(action[1])
    return sorted(chans)


class _ChannelRow:
    """The widgets of one grid row. Not itself a QWidget — the grid owns them."""

    def __init__(self, grid, row, ch, kb_text, gp_text):
        self.ch = ch
        color = CHANNEL_COLORS.get(ch, AUX_COLOR)
        name = QLabel(f"CH{ch}  {CHANNEL_LABELS.get(ch, '')}")
        name.setFixedWidth(110)
        name.setStyleSheet("font-family: Consolas; font-size: 11px;")
        grid.addWidget(name, row, 0)
        self.bar = QProgressBar()
        self.bar.setRange(988, 2012)
        self.bar.setValue(1500)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(16)
        self.bar.setFixedWidth(380)
        self.bar.setStyleSheet(
            f"QProgressBar::chunk {{ background: {color}; }}")
        grid.addWidget(self.bar, row, 1)
        self.value = QLabel("----")
        self.value.setFixedWidth(40)
        self.value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.value.setStyleSheet("font-family: Consolas; font-size: 11px;")
        grid.addWidget(self.value, row, 2)
        self.kb = QLabel(kb_text)
        self.kb.setFixedWidth(96)
        self.kb.setAlignment(Qt.AlignCenter)
        grid.addWidget(self.kb, row, 3)
        self.gp = QLabel(gp_text)
        self.gp.setFixedWidth(72)
        self.gp.setAlignment(Qt.AlignCenter)
        grid.addWidget(self.gp, row, 4)


class FlightTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        # NoFocus: a focused scroll area would consume the arrow keys that
        # are supposed to fly the drone. Wheel/scrollbar still work.
        scroll.setFocusPolicy(Qt.NoFocus)
        content = QWidget()
        layout = QVBoxLayout(content)

        self._banner = QLabel("FOCUS LOST — held keys cleared, sticks centered")
        self._banner.setStyleSheet(
            "background:#a00;color:white;font-weight:bold;padding:4px;")
        self._banner.hide()
        layout.addWidget(self._banner)

        self._grid_host = QWidget()
        self._grid = QGridLayout(self._grid_host)
        self._grid.setVerticalSpacing(3)
        # Fixed column widths + centered host keep the bars a sane length at
        # any window size instead of stretching edge to edge.
        layout.addWidget(self._grid_host, 0, Qt.AlignHCenter)

        self._telemetry = QLabel("no telemetry yet")
        self._telemetry.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._telemetry)
        self._status = QLabel("Not connected")
        self._status.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._status)
        layout.addStretch(1)

        scroll.setWidget(content)
        outer.addWidget(scroll)

        self._rows = {}
        self.rebuild_rows()

    def rebuild_rows(self):
        """(Re)create channel rows — called when a template/binding changes."""
        while self._grid.count():
            item = self._grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._rows = {}
        for col, text in enumerate(_HEADERS):
            header = QLabel(text)
            header.setStyleSheet("font-weight: bold;")
            header.setAlignment(Qt.AlignCenter)
            self._grid.addWidget(header, 0, col)
        binds = channel_bindings(config.KEY_BINDINGS, config.GAMEPAD_AXIS_MAP,
                                 config.GAMEPAD_BUTTON_MAP)
        chans = channels_to_show(config.KEY_BINDINGS, config.GAMEPAD_AXIS_MAP,
                                 config.GAMEPAD_BUTTON_MAP)
        for i, ch in enumerate(chans):
            info = binds.get(ch, {"keyboard": "", "gamepad": ""})
            self._rows[ch] = _ChannelRow(self._grid, i + 1, ch,
                                         info["keyboard"], info["gamepad"])

    def update_display(self, snapshot, telemetry, stats, armed, link_alive):
        for ch, row in self._rows.items():
            us = crsf_to_us(snapshot[ch - 1])
            row.bar.setValue(us)
            row.value.setText(f"{us:4d}")

        parts = []
        if telemetry.get("rssi_1") is not None:
            parts.append(f"RSSI {telemetry['rssi_1']}dBm  "
                         f"LQ {telemetry.get('link_quality', 0)}%  "
                         f"SNR {telemetry.get('snr', 0)}dB")
        if telemetry.get("battery_voltage") is not None:
            bat = f"Bat {telemetry['battery_voltage']:.1f}V"
            if telemetry.get("battery_remaining") is not None:
                bat += f" {telemetry['battery_remaining']}%"
            parts.append(bat)
        if telemetry.get("flight_mode") is not None:
            parts.append(str(telemetry["flight_mode"]))
        self._telemetry.setText("    ".join(parts) if parts else "no telemetry yet")

        arm_txt = "ARMED" if armed else "DISARMED"
        link_txt = "link ok" if link_alive else "LINK STALE"
        if stats is not None:
            rate = stats.sent / max(time.monotonic() - stats.t_start, 0.001)
            tx_txt = f"tx={stats.sent} ({rate:.0f}/s) err={stats.errs}"
        else:
            tx_txt = ""
        self._status.setText(f"{arm_txt}    {link_txt}    {tx_txt}")

    def set_focus_lost(self, lost):
        self._banner.setVisible(bool(lost))

    def set_disconnected(self):
        self._status.setText("Not connected")
        self._telemetry.setText("no telemetry yet")
        self.set_focus_lost(False)

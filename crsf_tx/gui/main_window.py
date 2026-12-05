"""main_window — assembles the ctlGUI single window.

State machine: SETUP (toolbar live, nothing running) -> CONNECTING
(ConnectWorker QThread) -> FLIGHT (sender thread + optional poller/viewer).
Teardown order in _disconnect() follows the the original GUI pitfalls: stop timers,
deactivate keys, set stop_event, join threads, stop monitor/viewer,
processEvents, safe-shutdown frames, close port.
"""

import sys
import time
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QTabWidget, QToolBar, QComboBox,
    QPushButton, QCheckBox, QLabel, QMessageBox, QInputDialog, QVBoxLayout,
    QSizePolicy,
)
import serial.tools.list_ports

from .. import config, settings
from ..channel_state import ChannelState
from ..control import (
    run_crsf_sender, send_safe_shutdown, apply_test_sweep, SenderStats,
)
from ..viewer import StreamViewer, scan_cameras, parse_stream_port
from ..cli import _trigger_firewall_prompt
from . import templates
from .key_capture import FlightKeyMixin, focus_loss_actions
from .flight_tab import FlightTab
from .keymap_tab import KeymapTab
from .gamepad_tab import GamepadTab
from .settings_tab import SettingsTab
from .help_tab import HelpTab
from .log_panel import LogPanel, install_router
from .workers import ConnectWorker

MODES = [("keyboard", "Keyboard"), ("gamepad", "Gamepad"),
         ("test", "Auto-sweep test"), ("handshake", "Handshake only")]

VIEWER_KINDS = ["None (control only)", "USB camera", "OpenHD UDP",
                "IP camera (rtsp/http)", "Generic UDP", "Custom URL"]


class MainWindow(FlightKeyMixin, QMainWindow):
    def __init__(self, settings_data, parent=None):
        super().__init__(parent)
        self.setWindowTitle("crsf_sender")
        self.resize(760, 640)
        # Below this the toolbar starts hiding items in the overflow chevron.
        self.setMinimumSize(720, 420)

        self._ui_state = {k: settings_data[k] for k in settings.UI_KEYS
                          if k in settings_data}
        self._gui_state = "SETUP"
        self._closing = False
        self._ser = None
        self._monitor = None
        self._state = None
        self._stop_event = None
        self._stats = None
        self._sender_thread = None
        self._poller = None
        self._viewer = None
        self._viewer_stop = None
        self._worker = None
        self._active_mode = "keyboard"
        self._viewer_source = self._ui_state.get("last_viewer_source")
        kind = self._ui_state.get("last_viewer_kind")
        if not (isinstance(kind, int) and 0 <= kind < len(VIEWER_KINDS)):
            kind = 0 if self._viewer_source is None else len(VIEWER_KINDS) - 1
        self._viewer_kind = kind
        self._init_flight_keys(None, None)

        self._router = install_router()
        self._build_toolbar()
        self._build_central()
        self._router.line.connect(self._log_panel.append_line)

        self._display_timer = QTimer(self)
        self._display_timer.timeout.connect(self._on_tick)
        self._display_timer.start(33)
        self._sweep_timer = QTimer(self)
        self._sweep_timer.timeout.connect(self._on_sweep_tick)
        self._sweep_t0 = 0.0

        print("crsf_sender GUI ready — pick a port and click Connect.")

    # ------------------------------------------------------------------ UI
    def _build_toolbar(self):
        tb = QToolBar("Connection")
        tb.setMovable(False)
        self.addToolBar(tb)

        tb.addWidget(QLabel(" Port: "))
        self._port_combo = QComboBox()
        # Device descriptions are long; cap the width (full text stays
        # visible in the dropdown list) so the toolbar fits at 720px.
        self._port_combo.setMaximumWidth(210)
        tb.addWidget(self._port_combo)
        refresh = QPushButton("⟳")
        refresh.setFixedWidth(28)
        refresh.setFocusPolicy(Qt.NoFocus)
        refresh.clicked.connect(self._refresh_ports)
        tb.addWidget(refresh)

        tb.addWidget(QLabel(" Baud: "))
        self._baud_combo = QComboBox()
        self._baud_combo.addItems([str(b) for b in config.BAUD_OPTIONS])
        default_baud = str(self._ui_state.get("last_baud", config.DEFAULT_BAUD))
        idx = self._baud_combo.findText(default_baud)
        self._baud_combo.setCurrentIndex(
            idx if idx >= 0
            else self._baud_combo.findText(str(config.DEFAULT_BAUD)))
        tb.addWidget(self._baud_combo)

        tb.addWidget(QLabel(" Mode: "))
        self._mode_combo = QComboBox()
        for key, label in MODES:
            self._mode_combo.addItem(label, key)
        last_mode = self._ui_state.get("last_mode", "keyboard")
        for i, (key, _label) in enumerate(MODES):
            if key == last_mode:
                self._mode_combo.setCurrentIndex(i)
        tb.addWidget(self._mode_combo)

        tb.addWidget(QLabel(" Viewer: "))
        self._viewer_combo = QComboBox()
        self._viewer_combo.addItems(VIEWER_KINDS)
        self._viewer_combo.setCurrentIndex(self._viewer_kind)
        self._viewer_combo.setToolTip(self._viewer_source or "no viewer")
        # `activated` (not currentIndexChanged) so re-picking the same kind
        # re-opens its detail dialog, e.g. to change the URL.
        self._viewer_combo.activated.connect(self._on_viewer_kind_selected)
        tb.addWidget(self._viewer_combo)

        # NoFocus on the buttons: a focused button would swallow Space (and
        # worse, Space would CLICK it) while flight keys are active. Mouse
        # clicks still work with NoFocus.
        self._connect_btn = QPushButton("Connect")
        self._connect_btn.setFocusPolicy(Qt.NoFocus)
        self._connect_btn.clicked.connect(self._on_connect_clicked)
        tb.addWidget(self._connect_btn)

        self._reopen_btn = QPushButton("Reopen viewer")
        self._reopen_btn.setFocusPolicy(Qt.NoFocus)
        self._reopen_btn.clicked.connect(self._reopen_viewer)
        self._reopen_btn.setVisible(False)
        tb.addWidget(self._reopen_btn)

        # Expanding spacer pushes Debug to the far right of the ribbon.
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)

        self._debug_check = QCheckBox("Debug")
        self._debug_check.setChecked(bool(self._ui_state.get("debug_panel_open",
                                                             False)))
        self._debug_check.setFocusPolicy(Qt.NoFocus)
        self._debug_check.setStyleSheet("QCheckBox { margin: 0 8px; }")
        self._debug_check.toggled.connect(self._on_debug_toggled)
        tb.addWidget(self._debug_check)

        self._refresh_ports()

    def _build_central(self):
        host = QWidget()
        layout = QVBoxLayout(host)

        self._tabs = QTabWidget()
        self._flight_tab = FlightTab()
        self._keymap_tab = KeymapTab(
            active_template=self._ui_state.get("active_keyboard_template"))
        self._gamepad_tab = GamepadTab(
            active_template=self._ui_state.get("active_gamepad_template"))
        self._settings_tab = SettingsTab()
        self._help_tab = HelpTab()
        self._tabs.addTab(self._flight_tab, "Flight")
        self._tabs.addTab(self._keymap_tab, "Keyboard Map")
        self._tabs.addTab(self._gamepad_tab, "Gamepad Map")
        self._tabs.addTab(self._settings_tab, "Settings")
        self._tabs.addTab(self._help_tab, "Help")
        # Arrow keys must fly the drone, never switch tabs: without NoFocus a
        # focused QTabBar consumes Left/Right before keyPressEvent sees them.
        self._tabs.tabBar().setFocusPolicy(Qt.NoFocus)
        self._tabs.currentChanged.connect(self._update_key_capture)
        layout.addWidget(self._tabs, 1)

        self._log_panel = LogPanel()
        self._log_panel.setVisible(self._debug_check.isChecked())
        layout.addWidget(self._log_panel)

        self.setCentralWidget(host)
        self.statusBar().showMessage("SETUP — not connected")

        self._keymap_tab.template_applied.connect(self._on_keyboard_template)
        self._keymap_tab.bindings_edited.connect(self._on_keyboard_edited)
        self._gamepad_tab.template_applied.connect(self._on_gamepad_template)
        self._gamepad_tab.mapping_edited.connect(self._on_gamepad_edited)
        self._gamepad_tab.deadzone_changed.connect(
            lambda v: (self._settings_tab.update_widget("GAMEPAD_DEADZONE", v),
                       self._save_settings()))
        self._settings_tab.changed.connect(self._on_setting_changed)

    # ------------------------------------------------------- toolbar slots
    def _refresh_ports(self):
        self._port_combo.clear()
        for p in serial.tools.list_ports.comports():
            self._port_combo.addItem(f"{p.device}  {p.description}", p.device)
        last = self._ui_state.get("last_port")
        if last is not None:
            for i in range(self._port_combo.count()):
                if self._port_combo.itemData(i) == last:
                    self._port_combo.setCurrentIndex(i)
                    break

    def _current_mode(self):
        return self._mode_combo.currentData()

    def _on_debug_toggled(self, checked):
        self._log_panel.setVisible(checked)
        self._ui_state["debug_panel_open"] = bool(checked)
        self._save_settings()

    def _on_viewer_kind_selected(self, index):
        prev_kind = self._viewer_kind
        prev_source = self._viewer_source
        if not self._apply_viewer_kind(index):
            # detail dialog cancelled — restore the previous selection
            self._viewer_source = prev_source
            self._viewer_combo.setCurrentIndex(prev_kind)
            return
        self._viewer_kind = index
        self._viewer_combo.setToolTip(self._viewer_source or "no viewer")
        self._ui_state["last_viewer_source"] = self._viewer_source
        self._ui_state["last_viewer_kind"] = index
        self._save_settings()

    def _apply_viewer_kind(self, index):
        """Resolve a viewer kind into self._viewer_source (may open a detail
        dialog). Returns False if the user cancelled."""
        if index == 0:
            self._viewer_source = None
            return True
        if index == 1:
            cams = scan_cameras()
            if not cams:
                QMessageBox.warning(self, "Viewer",
                                    "No USB cameras detected (or ffmpeg missing — "
                                    "run: python get_ffmpeg.py).")
                return False
            cam, ok = QInputDialog.getItem(self, "USB camera", "Camera:",
                                           cams, 0, False)
            if not ok:
                return False
            self._viewer_source = f"cam:{cam}"
            return True
        if index == 2:
            url, ok = QInputDialog.getText(self, "OpenHD UDP", "URL:",
                                           text=config.STREAM_URL)
            if not ok or not url.strip():
                return False
            config.OPENHD_ENABLED = True
            _trigger_firewall_prompt(parse_stream_port(url.strip()))
            self._viewer_source = url.strip()
            return True
        if index == 3:
            url, ok = QInputDialog.getText(self, "IP camera",
                                           "rtsp:// or http:// URL:")
            if not ok or not url.strip():
                return False
            config.OPENHD_ENABLED = False
            self._viewer_source = url.strip()
            return True
        if index == 4:
            url, ok = QInputDialog.getText(self, "Generic UDP", "URL:",
                                           text="udp://@0.0.0.0:5600")
            if not ok or not url.strip():
                return False
            config.OPENHD_ENABLED = False
            _trigger_firewall_prompt(parse_stream_port(url.strip()))
            self._viewer_source = url.strip()
            return True
        url, ok = QInputDialog.getText(self, "Custom URL", "Stream URL:")
        if not ok or not url.strip():
            return False
        if url.strip().lower().startswith("udp://"):
            _trigger_firewall_prompt(parse_stream_port(url.strip()))
        self._viewer_source = url.strip()
        return True

    # ------------------------------------------------------ connect / run
    def _on_connect_clicked(self):
        if self._gui_state == "FLIGHT":
            self._disconnect()
            return
        if self._gui_state != "SETUP":
            return
        port = self._port_combo.currentData()
        if port is None:
            QMessageBox.warning(self, "Connect", "No serial port selected.")
            return
        baud = int(self._baud_combo.currentText())
        self._gui_state = "CONNECTING"
        self._set_toolbar_enabled(False)
        self._connect_btn.setEnabled(False)
        self.statusBar().showMessage("CONNECTING...")
        self._worker = ConnectWorker(port, baud, parent=self)
        self._worker.progress.connect(
            lambda msg: (self.statusBar().showMessage(msg), print(msg)))
        self._worker.connected.connect(self._on_connected)
        self._worker.failed.connect(self._on_connect_failed)
        self._worker.start()

    def _on_connect_failed(self, message):
        self._worker = None
        self._gui_state = "SETUP"
        self._set_toolbar_enabled(True)
        self._connect_btn.setEnabled(True)
        self.statusBar().showMessage("SETUP — connect failed")
        QMessageBox.critical(self, "Connect failed", message)

    def _on_connected(self, ser, monitor, rate_hz):
        self._worker = None
        if self._closing:
            monitor.stop()
            try:
                ser.close()
            except Exception:
                pass
            return
        self._ser = ser
        self._monitor = monitor
        self._state = ChannelState()
        self._stop_event = threading.Event()
        self._stats = SenderStats()
        self._active_mode = self._current_mode()

        sender_rate = (config.HANDSHAKE_RATE_HZ
                       if self._active_mode == "handshake" else rate_hz)
        skip_held = (self._active_mode != "keyboard")
        self._sender_thread = threading.Thread(
            target=run_crsf_sender,
            args=(ser, self._state, sender_rate, config.THROTTLE_STEP_PER_SEC,
                  monitor, self._stop_event),
            kwargs={"skip_held": skip_held, "stats": self._stats},
            daemon=True, name="CRSFSender")
        self._sender_thread.start()

        if self._active_mode == "gamepad":
            from ..gamepad import GamepadPoller
            self._poller = GamepadPoller(self._state, self._stop_event,
                                         monitor)
            self._poller.start()
        if self._active_mode == "test":
            self._sweep_t0 = time.monotonic()
            self._sweep_timer.start(20)

        if config.ENABLE_VIEWER and self._viewer_source is not None:
            # Dedicated event: ffplay exiting must NOT stop control
            # (spec error handling: "control unaffected").
            self._viewer_stop = threading.Event()
            self._viewer = StreamViewer(self._viewer_stop,
                                        source=self._viewer_source)
            self._viewer.start()

        self._init_flight_keys(self._state, monitor)
        self._gui_state = "FLIGHT"
        self._connect_btn.setText("Disconnect")
        self._connect_btn.setEnabled(True)
        self.statusBar().showMessage(
            f"FLIGHT — {self._active_mode} @ {sender_rate:.0f} Hz")
        print(f"Connected — {self._active_mode} mode @ {sender_rate:.0f} Hz.")
        self._update_key_capture()

        self._ui_state["last_port"] = self._port_combo.currentData()
        self._ui_state["last_baud"] = int(self._baud_combo.currentText())
        self._ui_state["last_mode"] = self._active_mode
        self._save_settings()

    def _disconnect(self):
        if self._gui_state != "FLIGHT":
            return
        self._sweep_timer.stop()
        self._set_flight_keys_active(False)
        if self._stop_event is not None:
            self._stop_event.set()
        if self._sender_thread is not None:
            self._sender_thread.join(timeout=2.0)
            if self._sender_thread.is_alive():
                sys.stderr.write("[CRSF] WARNING: sender did not stop cleanly.\n")
        if self._poller is not None:
            self._poller.stop()
            self._poller = None
        if self._monitor is not None:
            self._monitor.stop()
        if self._viewer is not None:
            self._viewer.stop()
            self._viewer = None
        self._viewer_stop = None
        self._reopen_btn.setVisible(False)
        QApplication.processEvents()   # flush queued cross-thread signals
        if self._ser is not None:
            print("Sending safe shutdown frames...")
            send_safe_shutdown(self._ser)
            try:
                self._ser.close()
            except Exception:
                pass
        self._ser = None
        self._monitor = None
        self._state = None
        self._stop_event = None
        self._stats = None
        self._sender_thread = None
        self._init_flight_keys(None, None)
        self._gui_state = "SETUP"
        self._connect_btn.setText("Connect")
        self._set_toolbar_enabled(True)
        self._flight_tab.set_disconnected()
        self.statusBar().showMessage("SETUP — not connected")
        print("Disconnected.")

    def _set_toolbar_enabled(self, enabled):
        self._port_combo.setEnabled(enabled)
        self._baud_combo.setEnabled(enabled)
        self._mode_combo.setEnabled(enabled)
        self._viewer_combo.setEnabled(enabled)

    # ------------------------------------------------------------- timers
    def _on_tick(self):
        if self._gui_state != "FLIGHT":
            return
        if self._stop_event is not None and self._stop_event.is_set():
            # gamepad quit button or control-thread failure
            self._disconnect()
            return
        if (self._viewer is not None and self._viewer_stop is not None
                and self._viewer_stop.is_set()):
            # ffplay exited or crashed — control unaffected (spec error handling)
            print("[Viewer] video window closed — control unaffected.")
            self._viewer.stop()
            self._viewer = None
            self._reopen_btn.setVisible(True)
        snapshot = self._state.snapshot()
        telemetry = self._monitor.get_telemetry()
        armed = snapshot[config.ARM_CHANNEL - 1] == config.ARM_CRSF
        link = self._monitor.is_link_alive(config.LINK_STALE_TIMEOUT_S)
        self._flight_tab.update_display(snapshot, telemetry, self._stats,
                                        armed, link)

    def _on_sweep_tick(self):
        if self._state is not None:
            apply_test_sweep(self._state, time.monotonic() - self._sweep_t0)

    def _reopen_viewer(self):
        if self._gui_state != "FLIGHT" or self._viewer_source is None:
            return
        self._reopen_btn.setVisible(False)
        self._viewer_stop = threading.Event()
        self._viewer = StreamViewer(self._viewer_stop,
                                    source=self._viewer_source)
        self._viewer.start()

    # -------------------------------------------------- key capture gating
    def _update_key_capture(self, *_args):
        active = (self._gui_state == "FLIGHT"
                  and self._active_mode == "keyboard"
                  and self._tabs.currentWidget() is self._flight_tab)
        self._set_flight_keys_active(active)
        if active:
            # Pull focus off any child widget so every key event reaches
            # keyPressEvent instead of being consumed by a combo/table/button.
            self.setFocus(Qt.OtherFocusReason)
        else:
            self._flight_tab.set_focus_lost(False)

    def _on_focus_lost(self, lost):
        # FlightKeyMixin hook — only meaningful while key capture is active.
        if self._fk_active or not lost:
            self._flight_tab.set_focus_lost(lost)

    # ---------------------------------------------------- template wiring
    def _on_keyboard_template(self, bindings, name):
        if self._state is not None:
            focus_loss_actions(self._state)
        templates.apply_keyboard(bindings)
        self._flight_tab.rebuild_rows()
        self._ui_state["active_keyboard_template"] = name
        self._save_settings()

    def _on_keyboard_edited(self, bindings):
        if self._state is not None:
            focus_loss_actions(self._state)
        templates.apply_keyboard(bindings)
        self._flight_tab.rebuild_rows()

    def _on_gamepad_template(self, mapping, name):
        templates.apply_gamepad(mapping)
        self._flight_tab.rebuild_rows()
        self._settings_tab.update_widget("GAMEPAD_DEADZONE",
                                         config.GAMEPAD_DEADZONE)
        self._ui_state["active_gamepad_template"] = name
        self._save_settings()

    def _on_gamepad_edited(self, mapping):
        templates.apply_gamepad(mapping)
        self._flight_tab.rebuild_rows()

    def _on_setting_changed(self, key, value):
        if key == "GAMEPAD_DEADZONE":
            self._gamepad_tab.set_deadzone_silently(value)
        self._save_settings()

    # -------------------------------------------------------- persistence
    def _save_settings(self):
        data = {k: getattr(config, k) for k in settings.TUNABLE_KEYS}
        data.update(self._ui_state)
        settings.save(data)

    # ------------------------------------------------------------ closing
    def closeEvent(self, event):
        self._closing = True
        if self._worker is not None and self._worker.isRunning():
            self.statusBar().showMessage("Waiting for connect to finish...")
            self._worker.wait(10000)
        self._disconnect()
        # Restore real streams so anything printing after the widget dies
        # doesn't crash (the original GUI pitfall #8).
        sys.stdout = sys.__stdout__
        sys.stderr = sys.__stderr__
        event.accept()

"""gamepad_tab — gamepad axis/button mapping editor with templates.

Capture-by-doing: the GamepadCaptureDialog polls pygame and reports which
axis moved (>0.5 from its baseline) or button was pressed. Works in SETUP —
pygame joysticks poll fine without a serial connection. While flying in
gamepad mode the GamepadPoller keeps its maps until the next connect, so
edits here are never applied mid-flight.
"""

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QPushButton,
    QTableWidget, QSpinBox, QDoubleSpinBox, QCheckBox, QMessageBox,
    QInputDialog, QDialog, QHeaderView,
)

from .. import config
from . import templates
from .keymap_tab import channel_combo, _update_value_fields, \
    _VALUE_A_TIP, _VALUE_B_TIP

AXIS_TYPES = ["proportional", "ramp"]
BUTTON_ACTIONS = ["set", "toggle", "center", "quit"]


def _centered_checkbox(checked):
    """A checkbox wrapped so it sits centered in its table cell. The wrapper
    exposes the checkbox as `.checkbox` for collect_mapping()."""
    host = QWidget()
    lay = QHBoxLayout(host)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setAlignment(Qt.AlignCenter)
    cb = QCheckBox()
    cb.setChecked(checked)
    lay.addWidget(cb)
    host.checkbox = cb
    return host


class GamepadCaptureDialog(QDialog):
    """'Move an axis or press a button…' — result_control is ("axis", idx),
    ("button", idx), or None if cancelled / no gamepad."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Detect control")
        self.result_control = None
        self._js = None
        self._pygame = None
        self._baseline = None
        self._prev = []

        layout = QVBoxLayout(self)
        self._label = QLabel("Move an axis or press a button…")
        layout.addWidget(self._label)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        layout.addWidget(cancel)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        try:
            import pygame
            self._pygame = pygame
            pygame.display.init()
            pygame.joystick.init()
            if pygame.joystick.get_count() == 0:
                self._label.setText("No gamepad detected — connect one and reopen.")
            else:
                self._js = pygame.joystick.Joystick(0)
                self._js.init()
                self._timer.start(50)
        except ImportError:
            self._label.setText("pygame not installed (pip install pygame).")

    def _poll(self):
        js = self._js
        self._pygame.event.pump()
        if self._baseline is None:
            self._baseline = [js.get_axis(i) for i in range(js.get_numaxes())]
            self._prev = [js.get_button(i) for i in range(js.get_numbuttons())]
            return
        for i in range(js.get_numaxes()):
            if abs(js.get_axis(i) - self._baseline[i]) > 0.5:
                self._finish(("axis", i))
                return
        for i in range(js.get_numbuttons()):
            cur = js.get_button(i)
            if cur and not self._prev[i]:
                self._finish(("button", i))
                return
            self._prev[i] = cur

    def _finish(self, control):
        self._timer.stop()
        self.result_control = control
        self.accept()


class GamepadTab(QWidget):
    AXIS_COLS = ("Axis", "Channel", "Type", "Invert", "Delete")
    BTN_COLS = ("Button", "Action", "Channel", "Value (µs)",
                "Toggle 2nd (µs)", "Delete")

    template_applied = Signal(dict, str)
    mapping_edited = Signal(dict)
    deadzone_changed = Signal(float)

    def __init__(self, active_template=None, parent=None):
        super().__init__(parent)
        self._loading = False
        layout = QVBoxLayout(self)

        top = QHBoxLayout()
        top.addWidget(QLabel("Template:"))
        self._template_combo = QComboBox()
        top.addWidget(self._template_combo, 1)
        save_btn = QPushButton("Save as…")
        save_btn.clicked.connect(self._save_as)
        top.addWidget(save_btn)
        detect_btn = QPushButton("Add keymap (detect)")
        detect_btn.clicked.connect(self._add_capture)
        top.addWidget(detect_btn)
        axis_btn = QPushButton("+ Axis")
        axis_btn.clicked.connect(lambda: self._add_axis_manual())
        top.addWidget(axis_btn)
        btn_btn = QPushButton("+ Button")
        btn_btn.clicked.connect(lambda: self._add_button_manual())
        top.addWidget(btn_btn)
        layout.addLayout(top)

        self._hint = QLabel("editing a built-in template — use Save as… to keep changes")
        self._hint.setStyleSheet("color:#c60;")
        self._hint.setAlignment(Qt.AlignCenter)
        self._hint.hide()
        layout.addWidget(self._hint)

        dz_row = QHBoxLayout()
        dz_row.addStretch(1)
        dz_row.addWidget(QLabel("Deadzone:"))
        self._deadzone = QDoubleSpinBox()
        self._deadzone.setRange(0.0, 0.99)
        self._deadzone.setDecimals(2)
        self._deadzone.setSingleStep(0.05)
        self._deadzone.setValue(float(config.GAMEPAD_DEADZONE))
        self._deadzone.setAlignment(Qt.AlignCenter)
        self._deadzone.valueChanged.connect(self._on_deadzone)
        dz_row.addWidget(self._deadzone)
        dz_row.addStretch(1)
        layout.addLayout(dz_row)

        axes_title = QLabel("Axes:")
        axes_title.setAlignment(Qt.AlignCenter)
        layout.addWidget(axes_title)
        self._axes = QTableWidget(0, len(self.AXIS_COLS))
        self._axes.setHorizontalHeaderLabels(self.AXIS_COLS)
        self._axes.verticalHeader().setVisible(False)
        self._axes.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._axes.setMaximumWidth(760)
        axes_row = QHBoxLayout()
        axes_row.addStretch(1)
        axes_row.addWidget(self._axes, 8)
        axes_row.addStretch(1)
        layout.addLayout(axes_row, 1)

        buttons_title = QLabel("Buttons:")
        buttons_title.setAlignment(Qt.AlignCenter)
        layout.addWidget(buttons_title)
        self._buttons = QTableWidget(0, len(self.BTN_COLS))
        self._buttons.setHorizontalHeaderLabels(self.BTN_COLS)
        self._buttons.verticalHeader().setVisible(False)
        self._buttons.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._buttons.setMaximumWidth(880)
        buttons_row = QHBoxLayout()
        buttons_row.addStretch(1)
        buttons_row.addWidget(self._buttons, 8)
        buttons_row.addStretch(1)
        layout.addLayout(buttons_row, 1)

        self._reload_template_list(select=active_template or templates.BUILTIN)
        self._template_combo.currentTextChanged.connect(self._on_template_selected)
        self._populate({"axes": config.GAMEPAD_AXIS_MAP,
                        "buttons": config.GAMEPAD_BUTTON_MAP,
                        "deadzone": config.GAMEPAD_DEADZONE})

    # ----- templates -----
    def _reload_template_list(self, select):
        self._template_combo.blockSignals(True)
        self._template_combo.clear()
        self._template_combo.addItems(templates.list_templates(templates.GAMEPAD))
        idx = self._template_combo.findText(select)
        self._template_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self._template_combo.blockSignals(False)

    def _on_template_selected(self, name):
        data = templates.load_template(templates.GAMEPAD, name)
        if data is None:
            QMessageBox.warning(self, "Template", f"Could not load '{name}'.")
            return
        self._hint.hide()
        self._populate(data)
        self.template_applied.emit(data, name)

    def _save_as(self):
        name, ok = QInputDialog.getText(self, "Save template", "Template name:")
        name = name.strip() if ok else ""
        if not name:
            return
        try:
            templates.save_template(templates.GAMEPAD, name, self.collect_mapping())
        except ValueError as e:
            QMessageBox.warning(self, "Save template", str(e))
            return
        self._hint.hide()
        self._reload_template_list(select=name)
        self.template_applied.emit(self.collect_mapping(), name)

    # ----- deadzone -----
    def _on_deadzone(self, value):
        config.GAMEPAD_DEADZONE = float(value)
        self.deadzone_changed.emit(float(value))
        self._emit_edited()

    def set_deadzone_silently(self, value):
        self._deadzone.blockSignals(True)
        self._deadzone.setValue(float(value))
        self._deadzone.blockSignals(False)

    # ----- tables -----
    def _populate(self, mapping):
        self._loading = True
        self._axes.setRowCount(0)
        self._buttons.setRowCount(0)
        for idx in sorted(mapping.get("axes", {})):
            self._append_axis_row(idx, mapping["axes"][idx])
        for idx in sorted(mapping.get("buttons", {})):
            self._append_button_row(idx, mapping["buttons"][idx])
        self.set_deadzone_silently(mapping.get("deadzone", config.GAMEPAD_DEADZONE))
        self._loading = False

    def _append_axis_row(self, idx, cfg):
        row = self._axes.rowCount()
        self._axes.insertRow(row)
        w_idx = QSpinBox(); w_idx.setRange(0, 15); w_idx.setValue(idx)
        w_idx.setAlignment(Qt.AlignCenter)
        w_idx.valueChanged.connect(self._emit_edited)
        self._axes.setCellWidget(row, 0, w_idx)
        w_ch = channel_combo(cfg["channel"], self._emit_edited)
        self._axes.setCellWidget(row, 1, w_ch)
        w_type = QComboBox(); w_type.addItems(AXIS_TYPES)
        w_type.setCurrentText(cfg["type"])
        w_type.currentTextChanged.connect(self._emit_edited)
        self._axes.setCellWidget(row, 2, w_type)
        w_inv = _centered_checkbox(bool(cfg.get("invert", False)))
        w_inv.checkbox.toggled.connect(self._emit_edited)
        self._axes.setCellWidget(row, 3, w_inv)
        rm = QPushButton("✕")
        rm.clicked.connect(lambda _=False, b=rm: self._remove_row(self._axes, 4, b))
        self._axes.setCellWidget(row, 4, rm)

    def _append_button_row(self, idx, action):
        row = self._buttons.rowCount()
        self._buttons.insertRow(row)
        w_idx = QSpinBox(); w_idx.setRange(0, 31); w_idx.setValue(idx)
        w_idx.setAlignment(Qt.AlignCenter)
        w_idx.valueChanged.connect(self._emit_edited)
        self._buttons.setCellWidget(row, 0, w_idx)
        w_act = QComboBox(); w_act.addItems(BUTTON_ACTIONS)
        w_act.setCurrentText(action[0])
        self._buttons.setCellWidget(row, 1, w_act)
        w_ch = channel_combo(action[1] if len(action) > 1 else 1,
                             self._emit_edited)
        self._buttons.setCellWidget(row, 2, w_ch)
        w_va = QSpinBox(); w_va.setRange(988, 2012)
        w_va.setValue(action[2] if len(action) > 2 else 1500)
        w_va.setAlignment(Qt.AlignCenter)
        w_va.setToolTip(_VALUE_A_TIP)
        w_va.valueChanged.connect(self._emit_edited)
        self._buttons.setCellWidget(row, 3, w_va)
        w_vb = QSpinBox(); w_vb.setRange(988, 2012)
        w_vb.setValue(action[3] if len(action) > 3 else 2000)
        w_vb.setAlignment(Qt.AlignCenter)
        w_vb.setToolTip(_VALUE_B_TIP)
        w_vb.valueChanged.connect(self._emit_edited)
        self._buttons.setCellWidget(row, 4, w_vb)
        _update_value_fields(action[0], w_ch, w_va, w_vb)
        w_act.currentTextChanged.connect(
            lambda kind, c=w_ch, a=w_va, b=w_vb: (
                _update_value_fields(kind, c, a, b), self._emit_edited()))
        rm = QPushButton("✕")
        rm.clicked.connect(lambda _=False, b=rm: self._remove_row(self._buttons, 5, b))
        self._buttons.setCellWidget(row, 5, rm)

    def _remove_row(self, table, btn_col, button):
        for row in range(table.rowCount()):
            if table.cellWidget(row, btn_col) is button:
                table.removeRow(row)
                break
        self._emit_edited()

    # ----- adding rows -----
    def _add_capture(self):
        dlg = GamepadCaptureDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_control:
            kind, idx = dlg.result_control
            if kind == "axis":
                self._append_axis_row(idx, {"channel": 1, "type": "proportional",
                                            "invert": False})
            else:
                self._append_button_row(idx, ("set", 5, 1000))
            self._emit_edited()

    def _add_axis_manual(self):
        self._append_axis_row(0, {"channel": 1, "type": "proportional",
                                  "invert": False})
        self._emit_edited()

    def _add_button_manual(self):
        self._append_button_row(0, ("set", 5, 1000))
        self._emit_edited()

    # ----- collect -----
    def collect_mapping(self):
        axes = {}
        for row in range(self._axes.rowCount()):
            idx = self._axes.cellWidget(row, 0).value()
            axes[idx] = {"channel": self._axes.cellWidget(row, 1).currentData(),
                         "type": self._axes.cellWidget(row, 2).currentText(),
                         "invert": self._axes.cellWidget(row, 3).checkbox.isChecked()}
        buttons = {}
        for row in range(self._buttons.rowCount()):
            idx = self._buttons.cellWidget(row, 0).value()
            kind = self._buttons.cellWidget(row, 1).currentText()
            ch = self._buttons.cellWidget(row, 2).currentData()
            va = self._buttons.cellWidget(row, 3).value()
            vb = self._buttons.cellWidget(row, 4).value()
            if kind == "quit":
                action = ("quit",)
            elif kind == "center":
                action = ("center", ch)
            elif kind == "toggle":
                action = ("toggle", ch, va, vb)
            else:
                action = ("set", ch, va)
            validated = config._validate_binding(str(idx), action)
            if validated:
                buttons[idx] = validated[1]
        return {"axes": axes, "buttons": buttons,
                "deadzone": self._deadzone.value()}

    def _emit_edited(self, *_args):
        if self._loading:
            return
        mapping = self.collect_mapping()
        name = self._template_combo.currentText()
        if templates.is_builtin(name):
            self._hint.show()
        else:
            try:
                templates.save_template(templates.GAMEPAD, name, mapping)
            except ValueError:
                pass
        self.mapping_edited.emit(mapping)

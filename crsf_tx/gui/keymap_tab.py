"""keymap_tab — keyboard bindings editor with template dropdown.

Editing rules mirror config._validate_binding exactly: channel 1-16, us
988-2012, toggle takes two values. Edits to a user profile auto-save to its
file; built-ins are read-only (a hint label points at Save as…).
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QPushButton,
    QTableWidget, QSpinBox, QMessageBox, QInputDialog, QHeaderView,
)

from .. import config
from . import templates
from .flight_tab import CHANNEL_LABELS
from .key_capture import qt_event_to_name, display_name

ACTIONS = ["axis_ramp_center", "axis_hold", "axis_ramp", "set",
           "toggle", "center", "quit"]


def channel_combo(value, on_change):
    """Dropdown of all 16 channels shown as '3 (Throttle)'. currentData()
    carries the channel number."""
    combo = QComboBox()
    for ch in range(1, 17):
        label = CHANNEL_LABELS.get(ch, f"CH{ch}")
        if " (" in label:                 # "Arm (AUX1)" -> "Arm"
            label = label.split(" (")[0]
        combo.addItem(f"{ch} ({label})", ch)
    combo.setCurrentIndex(value - 1)
    combo.currentIndexChanged.connect(on_change)
    return combo


class KeyCaptureButton(QPushButton):
    """Shows the bound key; click → 'press any key…' captures the next press."""

    captured = Signal(str)

    def __init__(self, name="", parent=None):
        super().__init__(parent)
        self._capturing = False
        self._name = ""
        self.set_name(name)
        self.clicked.connect(self._begin)

    def name(self):
        return self._name

    def set_name(self, name):
        self._name = name
        self.setText(display_name(name) if name else "—")

    def _begin(self):
        self._capturing = True
        self.setText("press any key…")
        self.grabKeyboard()

    def keyPressEvent(self, event):
        if not self._capturing:
            return super().keyPressEvent(event)
        if event.isAutoRepeat():
            return
        self.releaseKeyboard()
        self._capturing = False
        name = qt_event_to_name(event)
        old = self._name
        if name:
            self.set_name(name)
            if name != old:
                self.captured.emit(name)
        else:
            self.set_name(old)


_VALUE_A_TIP = ("Target value in µs (988–2012).\n"
                "set / axis actions: the value the channel is driven to.\n"
                "toggle: the FIRST of the two values to flip between.\n"
                "Unused (grayed out) for center and quit.")
_VALUE_B_TIP = ("SECOND toggle value in µs (988–2012).\n"
                "Only used by 'toggle' — the channel flips between "
                "Value 1 and Value 2.")


def _update_value_fields(kind, ch, va, vb):
    """Enable only the fields the selected action actually uses."""
    ch.setEnabled(kind != "quit")
    va.setEnabled(kind in ("axis_hold", "axis_ramp", "axis_ramp_center",
                           "set", "toggle"))
    vb.setEnabled(kind == "toggle")


class KeymapTab(QWidget):
    COLS = ("Key", "Action", "Channel", "Value (µs)", "Toggle 2nd (µs)", "Delete")

    template_applied = Signal(dict, str)   # bindings, template name
    bindings_edited = Signal(dict)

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
        add_btn = QPushButton("Add keymap")
        add_btn.clicked.connect(self._add_row)
        top.addWidget(add_btn)
        layout.addLayout(top)

        self._hint = QLabel("editing a built-in template — use Save as… to keep changes")
        self._hint.setStyleSheet("color:#c60;")
        self._hint.setAlignment(Qt.AlignCenter)
        self._hint.hide()
        layout.addWidget(self._hint)

        self._table = QTableWidget(0, len(self.COLS))
        self._table.setHorizontalHeaderLabels(self.COLS)
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        # Cap the width and center the table so columns don't stretch
        # edge-to-edge on wide windows.
        self._table.setMaximumWidth(880)
        table_row = QHBoxLayout()
        table_row.addStretch(1)
        table_row.addWidget(self._table, 8)
        table_row.addStretch(1)
        layout.addLayout(table_row, 1)

        self._reload_template_list(select=active_template or templates.BUILTIN)
        self._template_combo.currentTextChanged.connect(self._on_template_selected)
        self._populate(config.KEY_BINDINGS)

    # ----- template handling -----
    def _reload_template_list(self, select):
        self._template_combo.blockSignals(True)
        self._template_combo.clear()
        self._template_combo.addItems(templates.list_templates(templates.KEYBOARD))
        idx = self._template_combo.findText(select)
        self._template_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self._template_combo.blockSignals(False)

    def _on_template_selected(self, name):
        data = templates.load_template(templates.KEYBOARD, name)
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
            templates.save_template(templates.KEYBOARD, name, self.collect_bindings())
        except ValueError as e:
            QMessageBox.warning(self, "Save template", str(e))
            return
        self._hint.hide()
        self._reload_template_list(select=name)
        self.template_applied.emit(self.collect_bindings(), name)

    # ----- table handling -----
    def _populate(self, bindings):
        self._loading = True
        self._table.setRowCount(0)
        for key, action in bindings.items():
            self._append_row(key, action)
        self._loading = False

    def _append_row(self, key, action):
        row = self._table.rowCount()
        self._table.insertRow(row)

        kbtn = KeyCaptureButton(key)
        kbtn.captured.connect(self._on_key_captured)
        self._table.setCellWidget(row, 0, kbtn)

        combo = QComboBox()
        combo.addItems(ACTIONS)
        combo.setCurrentText(action[0])
        self._table.setCellWidget(row, 1, combo)

        ch = channel_combo(action[1] if len(action) > 1 else 1,
                           self._emit_edited)
        self._table.setCellWidget(row, 2, ch)

        va = QSpinBox()
        va.setRange(988, 2012)
        va.setValue(action[2] if len(action) > 2 else 1500)
        va.setAlignment(Qt.AlignCenter)
        va.setToolTip(_VALUE_A_TIP)
        va.valueChanged.connect(self._emit_edited)
        self._table.setCellWidget(row, 3, va)

        vb = QSpinBox()
        vb.setRange(988, 2012)
        vb.setValue(action[3] if len(action) > 3 else 2000)
        vb.setAlignment(Qt.AlignCenter)
        vb.setToolTip(_VALUE_B_TIP)
        vb.valueChanged.connect(self._emit_edited)
        self._table.setCellWidget(row, 4, vb)

        _update_value_fields(action[0], ch, va, vb)
        combo.currentTextChanged.connect(
            lambda kind, c=ch, a=va, b=vb: (_update_value_fields(kind, c, a, b),
                                            self._emit_edited()))

        rm = QPushButton("✕")
        rm.clicked.connect(lambda _=False, b=rm: self._remove_row_of(b))
        self._table.setCellWidget(row, 5, rm)

    def _remove_row_of(self, button):
        for row in range(self._table.rowCount()):
            if self._table.cellWidget(row, 5) is button:
                self._table.removeRow(row)
                break
        self._emit_edited()

    def _add_row(self):
        self._append_row("", ("set", 5, 1000))
        self._emit_edited()

    def _on_key_captured(self, name):
        sender = self.sender()
        for row in range(self._table.rowCount()):
            btn = self._table.cellWidget(row, 0)
            if btn is not sender and btn.name() == name:
                ans = QMessageBox.question(
                    self, "Key in use",
                    f"'{display_name(name)}' is already bound. Replace that binding?")
                if ans == QMessageBox.StandardButton.Yes:
                    self._table.removeRow(row)
                else:
                    sender.set_name("")
                break
        self._emit_edited()

    def collect_bindings(self):
        """Read the table into a validated bindings dict (invalid rows dropped)."""
        out = {}
        for row in range(self._table.rowCount()):
            key = self._table.cellWidget(row, 0).name()
            if not key:
                continue
            kind = self._table.cellWidget(row, 1).currentText()
            ch = self._table.cellWidget(row, 2).currentData()
            va = self._table.cellWidget(row, 3).value()
            vb = self._table.cellWidget(row, 4).value()
            if kind == "quit":
                action = ("quit",)
            elif kind == "center":
                action = ("center", ch)
            elif kind == "toggle":
                action = ("toggle", ch, va, vb)
            else:
                action = (kind, ch, va)
            validated = config._validate_binding(key, action)
            if validated:
                out[validated[0]] = validated[1]
        return out

    def _emit_edited(self, *_args):
        if self._loading:
            return
        bindings = self.collect_bindings()
        name = self._template_combo.currentText()
        if templates.is_builtin(name):
            self._hint.show()
        else:
            try:
                templates.save_template(templates.KEYBOARD, name, bindings)
            except ValueError:
                pass
        self.bindings_edited.emit(bindings)

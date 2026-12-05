"""settings_tab — the curated settings form (spec: Settings tab section).

Each edit applies to the live config module immediately and emits changed();
MainWindow persists to settings.json. Excluded config constants stay code-only.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QFormLayout, QGroupBox, QCheckBox, QSpinBox,
    QDoubleSpinBox, QLineEdit, QPushButton, QScrollArea, QFrame,
)

from .. import config, settings

# (config key, label, kind, min, max)
FIELDS = [
    ("Sticks & rates", [
        ("THROTTLE_STEP_PER_SEC", "Throttle ramp (CRSF units/s)", "int", 100, 8000),
        ("STICK_RAMP_UP_PER_SEC", "Stick ramp up (CRSF units/s)", "int", 100, 12000),
        ("STICK_RAMP_DOWN_PER_SEC", "Stick ramp down (CRSF units/s)", "int", 100, 12000),
        ("STICK_DEFLECTION", "Max stick deflection (CRSF units)", "int", 50, 819),
        ("GAMEPAD_DEADZONE", "Gamepad deadzone", "float", 0.0, 0.99),
    ]),
    ("Safety", [
        ("REQUIRE_LINK_FOR_ARM", "Require healthy link to arm", "bool", None, None),
        ("MAX_HOLD_S", "Stuck-stick watchdog (s)", "float", 0.5, 30.0),
        ("LINK_STALE_TIMEOUT_S", "Link stale timeout (s)", "float", 0.2, 10.0),
    ]),
    ("Connection", [
        ("ENABLE_ESP32_RESET", "Reset ESP32 on connect", "bool", None, None),
        ("DEFAULT_RUN_RATE_HZ", "Fallback TX rate (Hz)", "int", 25, 1000),
    ]),
    ("Video", [
        ("ENABLE_VIEWER", "Enable video viewer", "bool", None, None),
        ("STREAM_URL", "Default stream URL", "str", None, None),
        ("OPENHD_ENABLED", "OpenHD registration for udp://", "bool", None, None),
        ("OPENHD_GROUND_IP", "OpenHD ground IP (blank = auto)", "optstr", None, None),
        ("STREAM_DISPLAY_WIDTH", "Viewer width (px)", "int", 160, 3840),
        ("STREAM_DISPLAY_HEIGHT", "Viewer height (px)", "int", 120, 2160),
    ]),
]


class SettingsTab(QWidget):
    changed = Signal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._widgets = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setFocusPolicy(Qt.NoFocus)
        content = QWidget()
        layout = QVBoxLayout(content)
        for group_name, fields in FIELDS:
            box = QGroupBox(group_name)
            form = QFormLayout(box)
            for key, label, kind, lo, hi in fields:
                form.addRow(label, self._make_widget(key, kind, lo, hi))
            keys = [f[0] for f in fields]
            reset = QPushButton("Reset to defaults")
            reset.clicked.connect(lambda _=False, ks=keys: self._reset_keys(ks))
            form.addRow("", reset)
            layout.addWidget(box)
        layout.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll)

    def _make_widget(self, key, kind, lo, hi):
        value = getattr(config, key)
        if kind == "bool":
            w = QCheckBox()
            w.setChecked(bool(value))
            w.toggled.connect(lambda v, k=key: self._apply(k, bool(v)))
        elif kind == "int":
            w = QSpinBox()
            w.setRange(lo, hi)
            w.setValue(int(value))
            w.valueChanged.connect(lambda v, k=key: self._apply(k, int(v)))
        elif kind == "float":
            w = QDoubleSpinBox()
            w.setRange(lo, hi)
            w.setDecimals(2)
            w.setSingleStep(0.05)
            w.setValue(float(value))
            w.valueChanged.connect(lambda v, k=key: self._apply(k, float(v)))
        elif kind == "optstr":
            w = QLineEdit("" if value is None else str(value))
            w.editingFinished.connect(
                lambda k=key: self._apply(k, self._widgets[k].text().strip() or None))
        else:  # str
            w = QLineEdit(str(value))
            w.editingFinished.connect(
                lambda k=key: self._apply(k, self._widgets[k].text().strip()))
        self._widgets[key] = w
        return w

    def _apply(self, key, value):
        setattr(config, key, value)
        self.changed.emit(key, value)

    def update_widget(self, key, value):
        """Sync a widget from outside (e.g. deadzone edited on the Gamepad tab)
        without re-emitting changed()."""
        w = self._widgets[key]
        w.blockSignals(True)
        if isinstance(w, QCheckBox):
            w.setChecked(bool(value))
        elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
            w.setValue(value)
        else:
            w.setText("" if value is None else str(value))
        w.blockSignals(False)

    def _reset_keys(self, keys):
        for key in keys:
            default = settings.DEFAULTS[key]
            w = self._widgets[key]
            if isinstance(w, QCheckBox):
                w.setChecked(bool(default))
            elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
                w.setValue(default)
            else:
                w.setText("" if default is None else str(default))
                self._apply(key, default)

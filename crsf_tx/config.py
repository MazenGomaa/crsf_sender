"""
config — all user-tunable settings in one place.

Every operational parameter lives here so there's a single file to review before
flight and a single place to change behavior.
"""

import json
import sys
import os

from .crsf_protocol import us_to_crsf, CRSF_MID

# ===========================================================================
# Connect / handshake
# ===========================================================================
ENABLE_ESP32_RESET     = True       # pulse DTR/RTS to reboot the module on connect
RESET_PULSE_MS         = 100        # how long to hold the ESP32 in reset
BOOT_WAIT_S            = 1.5        # wait after releasing reset for firmware to boot
HANDSHAKE_RATE_HZ      = 5          # safe-channels rate while waiting for RADIO_ID
HANDSHAKE_TIMEOUT_S    = 5.0        # how long to wait for RADIO_ID before giving up
DEFAULT_RUN_RATE_HZ    = 250        # control rate if the module never sends RADIO_ID

# ===========================================================================
# Stick behavior
# ===========================================================================
THROTTLE_STEP_PER_SEC  = 1500       # throttle ramp speed while held (CRSF units/sec)
STICK_DEFLECTION       = 700        # max deflection from center for held axes (<=819)
STICK_RAMP_UP_PER_SEC   = 3000      # stick deflection speed while key held (CRSF units/sec)
STICK_RAMP_DOWN_PER_SEC = 3000      # stick return-to-center speed on release (CRSF units/sec)

# SAFETY: hard cap on the dt fed to rate-based stick math. If the control loop
# stalls, dt could spike and the throttle ramp would jump a large amount in one
# tick (a violent climb mid-air). Clamping bounds the worst-case per-tick
# throttle change to THROTTLE_STEP_PER_SEC * MAX_CONTROL_DT_S CRSF units.
MAX_CONTROL_DT_S       = 0.05

# SAFETY: stuck-stick watchdog. If a key-release event is lost (window focus
# loss, alt-tab, OS stealing input), a held axis would otherwise stay deflected
# forever. Any axis held longer than this is auto-released/centered; the operator
# re-presses for a longer deliberate hold.
MAX_HOLD_S             = 3.0

# Pre-arm gate: if True, the keyboard arm action is refused unless the link is
# alive (a CRSF frame received within LINK_STALE_TIMEOUT_S) AND the handshake
# locked (a RADIO_ID was seen at least once). Disarming is ALWAYS allowed.
REQUIRE_LINK_FOR_ARM   = True

# ===========================================================================
# Serial
# ===========================================================================
BAUD_OPTIONS = [115200, 230400, 400000, 420000, 460800, 921000]
DEFAULT_BAUD = 115200               # works on DOIT ESP32
# Bound a stalled write to ~5 frames at 250Hz rather than 50. A transient
# USB/flow-control hiccup must not freeze the control loop.
SERIAL_WRITE_TIMEOUT_S = 0.02
# Link is considered "stale" if no CRSF frames have been received from the
# module for this many seconds. Used by the status line and the pre-arm gate.
LINK_STALE_TIMEOUT_S   = 1.0

# ===========================================================================
# Viewer / video stream
# ===========================================================================
CAPTURE_DEVICE_INDEX   = 0            # default camera index; overridable at startup
STREAM_URL             = "udp://@0.0.0.0:5600"  # default OpenHD RTP stream
OPENHD_ENABLED         = True
OPENHD_GROUND_IP       = None         # None = auto-detect from WiFi gateway
OPENHD_TELEMETRY_PORT  = 5760         # TCP port that triggers OpenHD video forwarding

ARM_CHANNEL            = 5              # channel that must be armed (AUX1)
ARM_VALUE              = 2000           # us value on the arm channel meaning "armed"

# Display sizing for network streams (the ffmpeg pipe is scaled to this). Smaller
# = less CPU for decode/display/copy. 640x480 is a good balance on a weak laptop.
CAPTURE_WIDTH          = None         # None = use STREAM_DISPLAY_WIDTH for streams
CAPTURE_HEIGHT         = None
STREAM_DISPLAY_WIDTH   = 640
STREAM_DISPLAY_HEIGHT  = 480
DISPLAY_FPS            = 30           # video window refresh rate (stays this smooth)

ENABLE_VIEWER          = True           # master switch for the pygame viewer
ENABLE_TELEMETRY_OVERLAY = True         # show telemetry footer on stream / telemetry window
TELEMETRY_ONLY_FPS     = 10            # refresh rate for telemetry-only window
TELEMETRY_ONLY_WIDTH   = 400           # compact telemetry window width
TELEMETRY_ONLY_HEIGHT  = 200           # compact telemetry window height

# ===========================================================================
# Startup channel values for keyboard/test mode (microseconds)
# ===========================================================================
STARTUP_VALUES_US = {
    1: 1500, 2: 1500, 3: 988, 4: 1500,
    5: 988,  6: 1000, 7: 1000, 8: 1000,
}

# ===========================================================================
# Keyboard map
# ===========================================================================
# Action grammar:
#   ("axis_hold", ch, us)        roll/pitch/yaw: deflect while held, auto-center on release
#   ("axis_ramp", ch, us)        throttle: ramp toward `us` while held, hold value
#   ("axis_ramp_center", ch, us) roll/pitch/yaw: ramp toward `us` while held,
#                                ramp back to center on release (smooth sticks)
#   ("set",       ch, us)        tap to set a channel
#   ("toggle",    ch, a, b)      tap to toggle between two values
#   ("center",    ch)            tap to snap to center (1500us)
#   ("quit",)                    exit
KEY_BINDINGS = {
    "left":  ("axis_ramp_center", 1, 1000),
    "right": ("axis_ramp_center", 1, 2000),
    "up":    ("axis_ramp_center", 2, 2000),
    "down":  ("axis_ramp_center", 2, 1000),
    "a":     ("axis_ramp_center", 4, 1000),
    "d":     ("axis_ramp_center", 4, 2000),
    "w":     ("axis_ramp", 3, 2000),
    "s":     ("axis_ramp", 3, 1000),
    "space": ("center",    3),
    "1": ("set", 5, 1000),
    "2": ("set", 5, 2000),
    "3": ("set", 6, 1000),
    "4": ("set", 6, 1500),
    "5": ("set", 6, 2000),
    "b": ("toggle", 7, 1000, 2000),
    "t": ("toggle", 9, 1000, 2000),
    "y": ("toggle", 10, 1000, 2000),
    "u": ("toggle", 11, 1000, 2000),
    "i": ("toggle", 12, 1000, 2000),
    "esc": ("quit",),
}

# ===========================================================================
# Key binding validation and JSON loading
# ===========================================================================
_VALID_ACTIONS = {
    "axis_hold":        2,  # (channel, us)
    "axis_ramp":        2,  # (channel, us)
    "axis_ramp_center": 2,  # (channel, us)
    "set":              2,  # (channel, us)
    "toggle":           3,  # (channel, us_a, us_b)
    "center":           1,  # (channel,)
    "quit":             0,  # no args
}


def _validate_binding(key, action):
    """Return (key, tuple(action)) if valid, else None. Warnings to stderr."""
    if not isinstance(action, (list, tuple)) or len(action) == 0:
        sys.stderr.write(f"[keybindings] '{key}': action must be a non-empty list\n")
        return None
    kind = action[0]
    if kind not in _VALID_ACTIONS:
        sys.stderr.write(f"[keybindings] '{key}': unknown action type '{kind}'\n")
        return None
    expected_args = _VALID_ACTIONS[kind]
    args = action[1:]
    if len(args) != expected_args:
        sys.stderr.write(
            f"[keybindings] '{key}': '{kind}' expects {expected_args} args, got {len(args)}\n")
        return None
    if expected_args >= 1:
        ch = args[0]
        if not isinstance(ch, int) or not (1 <= ch <= 16):
            sys.stderr.write(f"[keybindings] '{key}': channel must be int 1-16, got {ch!r}\n")
            return None
    for us_val in args[1:] if kind != "center" else []:
        if not isinstance(us_val, (int, float)) or not (988 <= us_val <= 2012):
            sys.stderr.write(
                f"[keybindings] '{key}': us value must be 988-2012, got {us_val!r}\n")
            return None
    return (key, tuple(action))


def load_keybindings(path):
    """Load and validate key bindings from a JSON file.

    Returns a dict of {key_name: action_tuple} with only valid entries,
    or None if the file doesn't exist or can't be parsed.
    """
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r") as f:
            raw = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        sys.stderr.write(f"[keybindings] error reading {path}: {e}\n")
        return None
    if not isinstance(raw, dict):
        sys.stderr.write(f"[keybindings] {path}: expected a JSON object at top level\n")
        return None
    result = {}
    for key, action in raw.items():
        validated = _validate_binding(key, action)
        if validated:
            result[validated[0]] = validated[1]
    if not result:
        sys.stderr.write(f"[keybindings] {path}: no valid entries, using defaults\n")
        return None
    return result


def _recompute_derived():
    """Recompute derived constants from KEY_BINDINGS. Called after loading custom bindings."""
    global ALL_AXIS_HOLD_CHANNELS, ALL_AXIS_RAMP_CENTER_CHANNELS, ARM_CRSF
    ALL_AXIS_HOLD_CHANNELS = frozenset(
        a[1] for a in KEY_BINDINGS.values() if a[0] == "axis_hold"
    )
    ALL_AXIS_RAMP_CENTER_CHANNELS = frozenset(
        a[1] for a in KEY_BINDINGS.values() if a[0] == "axis_ramp_center"
    )
    ARM_CRSF = us_to_crsf(ARM_VALUE)


# ===========================================================================
# Gamepad mapping
# ===========================================================================
GAMEPAD_DEADZONE = 0.05              # axis values below this treated as zero
GAMEPAD_POLL_HZ  = 100               # gamepad polling rate

# Default Mode 2 axis mapping (pygame axis index -> channel config)
GAMEPAD_AXIS_MAP = {
    0: {"channel": 4, "type": "proportional", "invert": False},   # left stick X -> yaw
    1: {"channel": 3, "type": "ramp",         "invert": True},    # left stick Y -> throttle
    2: {"channel": 1, "type": "proportional", "invert": False},   # right stick X -> roll
    3: {"channel": 2, "type": "proportional", "invert": True},    # right stick Y -> pitch
}

# Default button mapping (pygame button index -> action tuple)
GAMEPAD_BUTTON_MAP = {
    0:  ("set", 5, 1000),              # X / cross     -> disarm
    1:  ("set", 5, 2000),              # O / circle    -> arm
    2:  ("toggle", 7, 1000, 2000),     # triangle      -> AUX3 toggle
    3:  ("center", 3),                 # square        -> throttle center
    4:  ("set", 6, 1000),              # L1            -> flight mode 1
    5:  ("set", 6, 2000),              # R1            -> flight mode 3
    6:  ("toggle", 9, 1000, 2000),     # L2            -> AUX5 toggle
    7:  ("toggle", 10, 1000, 2000),    # R2            -> AUX6 toggle
    8:  ("toggle", 11, 1000, 2000),    # share/create  -> AUX7 toggle
    9:  ("toggle", 12, 1000, 2000),    # options/start -> AUX8 toggle
    10: ("quit",),                     # PS button     -> quit
}

_AXIS_ACTIONS = frozenset({"axis_hold", "axis_ramp", "axis_ramp_center"})


def _validate_axis_entry(idx_str, entry):
    """Validate a single axis mapping entry. Returns (int_idx, dict) or None."""
    try:
        idx = int(idx_str)
    except (ValueError, TypeError):
        sys.stderr.write(f"[gamepad] axis key '{idx_str}': must be an integer\n")
        return None
    if idx < 0:
        sys.stderr.write(f"[gamepad] axis key '{idx_str}': must be non-negative\n")
        return None
    if not isinstance(entry, dict):
        sys.stderr.write(f"[gamepad] axis {idx}: must be an object\n")
        return None
    ch = entry.get("channel")
    if not isinstance(ch, int) or not (1 <= ch <= 16):
        sys.stderr.write(f"[gamepad] axis {idx}: channel must be int 1-16, got {ch!r}\n")
        return None
    atype = entry.get("type")
    if atype not in ("proportional", "ramp"):
        sys.stderr.write(
            f"[gamepad] axis {idx}: type must be 'proportional' or 'ramp', got {atype!r}\n")
        return None
    invert = entry.get("invert", False)
    if not isinstance(invert, bool):
        sys.stderr.write(f"[gamepad] axis {idx}: invert must be bool, got {invert!r}\n")
        return None
    return (idx, {"channel": ch, "type": atype, "invert": invert})


def load_gamepad_mapping(path):
    """Load and validate gamepad mappings from a JSON file.

    Returns {"axes": {int: dict}, "buttons": {int: tuple}, "deadzone": float}
    or None if the file doesn't exist or can't be parsed.
    """
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r") as f:
            raw = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        sys.stderr.write(f"[gamepad] error reading {path}: {e}\n")
        return None
    if not isinstance(raw, dict):
        sys.stderr.write(f"[gamepad] {path}: expected a JSON object at top level\n")
        return None

    result = {"axes": {}, "buttons": {}, "deadzone": GAMEPAD_DEADZONE}

    if "deadzone" in raw:
        dz = raw["deadzone"]
        if isinstance(dz, (int, float)) and 0.0 <= dz < 1.0:
            result["deadzone"] = float(dz)
        else:
            sys.stderr.write(f"[gamepad] deadzone must be a number in [0.0, 1.0), got {dz!r}\n")

    if "axes" in raw and isinstance(raw["axes"], dict):
        for idx_str, entry in raw["axes"].items():
            validated = _validate_axis_entry(idx_str, entry)
            if validated:
                result["axes"][validated[0]] = validated[1]

    if "buttons" in raw and isinstance(raw["buttons"], dict):
        for idx_str, action in raw["buttons"].items():
            try:
                idx = int(idx_str)
            except (ValueError, TypeError):
                sys.stderr.write(f"[gamepad] button key '{idx_str}': must be an integer\n")
                continue
            if idx < 0:
                sys.stderr.write(f"[gamepad] button key '{idx_str}': must be non-negative\n")
                continue
            validated = _validate_binding(str(idx), action)
            if validated is None:
                continue
            action_type = validated[1][0]
            if action_type in _AXIS_ACTIONS:
                sys.stderr.write(
                    f"[gamepad] button {idx}: axis action '{action_type}' not valid for buttons\n")
                continue
            result["buttons"][idx] = validated[1]

    if not result["axes"] and not result["buttons"]:
        sys.stderr.write(f"[gamepad] {path}: no valid entries, using defaults\n")
        return None
    return result


# ===========================================================================
# Derived constants (computed from above, recomputed if custom bindings load)
# ===========================================================================
ARM_CRSF = us_to_crsf(ARM_VALUE)

ALL_AXIS_HOLD_CHANNELS = frozenset(
    a[1] for a in KEY_BINDINGS.values() if a[0] == "axis_hold"
)

ALL_AXIS_RAMP_CENTER_CHANNELS = frozenset(
    a[1] for a in KEY_BINDINGS.values() if a[0] == "axis_ramp_center"
)

# Load custom bindings at module init (if file exists).
_custom = load_keybindings("keybindings.json")
if _custom is not None:
    KEY_BINDINGS = _custom
    _recompute_derived()
del _custom

# Load custom gamepad mappings at module init (if file exists).
_gp_custom = load_gamepad_mapping("gamepad_mapping.json")
if _gp_custom is not None:
    if _gp_custom["axes"]:
        GAMEPAD_AXIS_MAP = _gp_custom["axes"]
    if _gp_custom["buttons"]:
        GAMEPAD_BUTTON_MAP = _gp_custom["buttons"]
    GAMEPAD_DEADZONE = _gp_custom["deadzone"]
del _gp_custom

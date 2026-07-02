# Gamepad Input Support — Design Spec

## Goal

Add generic gamepad/joystick support (PS4, PS5, any USB gamepad) as an alternative input method to keyboard. Selected at startup via a CLI menu choice after the serial handshake. Sticks drive CRSF channels with analog proportional control; buttons trigger the same action grammar as keyboard bindings.

## Architecture

A new `GamepadPoller` thread reads stick axes and button presses from pygame at ~100Hz and writes to `ChannelState`. The existing `run_crsf_sender` thread picks up those values and sends CRSF frames at 250Hz — unchanged from keyboard mode.

```
Startup menu              GamepadPoller thread        CRSFSender thread
────────────              ──────────────────          ──────────────────
serial + handshake        pygame.joystick poll        tight loop @ module Hz
select "gamepad" mode     sticks -> proportional CH   read ChannelState.snapshot()
                          throttle -> ramp integrator build + write CRSF frame
                          buttons -> set/toggle CH
                          deadzone filtering
```

The mode choice happens in `cli.py` after the handshake — a new `select_input_mode()` menu presented when the user selects keyboard mode. If "gamepad" is chosen, `modes.py` starts a `GamepadPoller` instead of a pynput keyboard listener. The CRSF sender thread is identical in both modes.

New file: `crsf_tx/gamepad.py` — contains `GamepadPoller` class and all pygame interaction. No pygame imports leak into any other file.

## Constraints

- Continue on the `crsf_sender` branch. Do not modify `master` or `the original GUI`.
- CLI app only — no PySide6 dependency.
- pygame is the gamepad library. Import is guarded — if pygame is not installed and the user selects gamepad mode, print an error and exit (same pattern as the pynput check for keyboard mode).
- Keyboard mode continues to work unchanged.
- The CRSF sender thread, detection system, and display loop are reused identically — only the input source changes.
- All 16 CRSF channels are addressable in gamepad mappings.

---

## 1. Stick Axis Mapping

### Proportional axes (roll, pitch, yaw)

The gamepad stick position maps directly to a CRSF channel value. pygame reports axes as -1.0 to +1.0 floats:

```
crsf_value = CRSF_MID + int(axis_value * STICK_DEFLECTION)
```

Stick at center = `CRSF_MID` (992). Full deflection = `CRSF_MID ± STICK_DEFLECTION` (292–1692).

A deadzone filters out stick drift near center. Default `GAMEPAD_DEADZONE = 0.05` — any axis value with absolute value below this is treated as 0.0. After deadzone, the remaining range is rescaled to 0.0–1.0 so there is no jump at the deadzone edge.

### Throttle axis (ramp integrator)

Left stick Y does not map proportionally. Pushing it up/down ramps the throttle at a rate proportional to stick deflection:

```
throttle_crsf += axis_value * THROTTLE_STEP_PER_SEC * dt
```

Stick at center = throttle holds. Stick pushed halfway up = ramps up at half speed. Full push = full ramp speed. This matches the keyboard W/S behavior but with analog granularity.

### Default Mode 2 mapping

| Gamepad Axis | pygame axis index | CRSF Channel | Behavior |
|---|---|---|---|
| Right stick X | 2 | CH1 (Roll) | Proportional |
| Right stick Y | 3 | CH2 (Pitch) | Proportional (inverted) |
| Left stick Y | 1 | CH3 (Throttle) | Ramp integrator (inverted) |
| Left stick X | 0 | CH4 (Yaw) | Proportional |

Y axes are inverted because pygame reports up as -1.0 but RC convention is up = 2000us.

## 2. Button Mapping

Buttons reuse the same action grammar as keyboard bindings (`set`, `toggle`, `center`, `quit`). The existing `_validate_binding()` in `config.py` validates them the same way. Axis actions (`axis_hold`, `axis_ramp`, `axis_ramp_center`) are NOT valid for buttons — those are stick-only concepts.

### Default button mapping

| PS Button | pygame index | Action |
|---|---|---|
| X (cross) | 0 | `("set", 5, 1000)` — disarm |
| O (circle) | 1 | `("set", 5, 2000)` — arm |
| Triangle | 2 | `("toggle", 7, 1000, 2000)` |
| Square | 3 | `("center", 3)` — throttle center |
| L1 | 4 | `("set", 6, 1000)` — flight mode 1 |
| R1 | 5 | `("set", 6, 2000)` — flight mode 3 |
| L2 | 6 | `("toggle", 9, 1000, 2000)` |
| R2 | 7 | `("toggle", 10, 1000, 2000)` |
| Share/Create | 8 | `("toggle", 11, 1000, 2000)` |
| Options/Start | 9 | `("toggle", 12, 1000, 2000)` |
| PS button | 10 | `("quit",)` |

### Pre-arm gate

The arm button (circle → `set 5 2000`) goes through the same `REQUIRE_LINK_FOR_ARM` check as the keyboard arm key. The `GamepadPoller` receives the `monitor` reference for this.

## 3. Custom Gamepad Mapping via JSON

### Loading

At startup, `config.py` checks for `gamepad_mapping.json` in the working directory:

- **File exists + valid JSON:** Replace default axis/button mappings with its contents.
- **File exists + bad JSON:** Print warning to stderr, fall back to hardcoded defaults.
- **File does not exist:** Use hardcoded defaults silently.

### File format

```json
{
  "axes": {
    "0": {"channel": 4, "type": "proportional"},
    "1": {"channel": 3, "type": "ramp", "invert": true},
    "2": {"channel": 1, "type": "proportional"},
    "3": {"channel": 2, "type": "proportional", "invert": true}
  },
  "buttons": {
    "0": ["set", 5, 1000],
    "1": ["set", 5, 2000],
    "2": ["toggle", 7, 1000, 2000],
    "3": ["center", 3],
    "10": ["quit"]
  },
  "deadzone": 0.05
}
```

### Validation

- **Axes:** `channel` must be 1-16. `type` must be `"proportional"` or `"ramp"`. `invert` is optional boolean (default false). Axis index keys are string representations of integers.
- **Buttons:** Same validation as keyboard key bindings — action type must be one of `set`, `toggle`, `center`, `quit`. Arg counts, channel range (1-16), us range (988-2012) enforced. Axis action types (`axis_hold`, `axis_ramp`, `axis_ramp_center`) are rejected for buttons.
- Invalid entries are rejected with a stderr warning. Valid entries are kept. If all entries are invalid, fall back to hardcoded defaults.

## 4. GamepadPoller Class

### Lifecycle

- Constructed with `ChannelState`, `stop_event`, axis/button mappings, `monitor` reference
- Runs on a daemon thread at `GAMEPAD_POLL_HZ` (default 100)
- On start: initializes `pygame.joystick` subsystem only (not display/audio), scans for connected joysticks, picks the first one, prints name/axis count/button count
- On no gamepad found: prints error to stderr, sets `stop_event`
- On thread crash: `ChannelState` retains last written values; CRSF sender continues (same failsafe pattern as detection worker)

### Per-tick behavior

1. Call `pygame.event.pump()` to process the event queue
2. Read all mapped axis values from `joystick.get_axis()`
3. Apply deadzone with rescaling
4. For proportional axes: compute CRSF value directly, write to `ChannelState`
5. For ramp axes: integrate `axis_value * THROTTLE_STEP_PER_SEC * dt`, clamp to CRSF range, write to `ChannelState`
6. For each mapped button: on press (transition from 0→1), apply the action (`set`, `toggle`, `center`, `quit`)

### Deadzone rescaling

After deadzone, the remaining range is rescaled so there's no discontinuity:

```python
if abs(value) < deadzone:
    value = 0.0
else:
    sign = 1.0 if value > 0 else -1.0
    value = sign * (abs(value) - deadzone) / (1.0 - deadzone)
```

## 5. Integration Points

### `cli.py` — `select_input_mode()`

New menu presented when the user selects keyboard mode:

```
Input mode:
  [1] Keyboard
  [2] Gamepad
```

### `app.py` — wiring

If gamepad is selected, `app.py` calls `run_gamepad()` instead of `run_keyboard()`.

### `modes.py` — `run_gamepad()`

New function parallel to `run_keyboard()`:

- Starts detection (same as keyboard mode)
- Starts `GamepadPoller` thread (replaces pynput listener)
- Starts `CRSFSender` thread (identical — uses `apply_held` but with no held keys, so it's a no-op pass-through; the gamepad writes directly to `ChannelState`)
- Runs display loop (identical to keyboard mode)
- Teardown: stop gamepad poller, stop CRSF sender, stop detection, destroy windows

### `config.py` — new constants

| Constant | Default | Meaning |
|---|---|---|
| `GAMEPAD_DEADZONE` | `0.05` | Axis values below this treated as zero |
| `GAMEPAD_POLL_HZ` | `100` | Gamepad polling rate |
| `GAMEPAD_AXIS_MAP` | Mode 2 dict | Default axis → channel mapping |
| `GAMEPAD_BUTTON_MAP` | See Section 2 | Default button → action mapping |

Plus `load_gamepad_mapping(path)` function with validation, same pattern as `load_keybindings()`.

## 6. File Changes

### New

| File | Purpose |
|---|---|
| `crsf_tx/gamepad.py` | `GamepadPoller` class, all pygame interaction |
| `gamepad_mapping.example.json` | Reference file showing default mappings |

### Modified

| File | Change |
|---|---|
| `crsf_tx/config.py` | Add gamepad constants, default mappings, `load_gamepad_mapping()` |
| `crsf_tx/modes.py` | Add `run_gamepad()` function |
| `crsf_tx/cli.py` | Add `select_input_mode()` menu |
| `crsf_tx/app.py` | Wire input mode selection, call `run_gamepad()` |

### Untouched

- `crsf_protocol.py` — no protocol changes
- `channel_state.py` — `ChannelState` used as-is (gamepad writes directly via `set_crsf`)
- `control.py` — `run_crsf_sender` and `apply_held` unchanged
- `serial_link.py` — no serial changes
- `video/` — no detection changes

## 7. Tests

| Test | Verifies |
|---|---|
| `test_proportional_axis_center` | Axis 0.0 → `CRSF_MID` |
| `test_proportional_axis_full_deflection` | Axis ±1.0 → `CRSF_MID ± STICK_DEFLECTION` |
| `test_proportional_axis_inverted` | Inverted axis flips sign |
| `test_deadzone_filters_small_values` | Values within deadzone → 0.0 |
| `test_deadzone_rescaling_no_jump` | Value just outside deadzone → near 0.0, not a jump |
| `test_throttle_ramp_integrates` | Ramp axis accumulates over multiple ticks |
| `test_throttle_ramp_holds_at_center` | Axis 0.0 → throttle value unchanged |
| `test_throttle_ramp_clamps` | Throttle stays within CRSF_MIN–CRSF_MAX |
| `test_button_set_action` | Button press writes channel value |
| `test_button_toggle_action` | Button press toggles between two values |
| `test_button_arm_blocked_without_link` | Arm button refused when link not healthy |
| `test_gamepad_mapping_load_valid` | Valid JSON overrides defaults |
| `test_gamepad_mapping_invalid_falls_back` | Bad JSON prints warning, uses defaults |
| `test_gamepad_mapping_rejects_axis_actions_on_buttons` | `axis_ramp_center` rejected for buttons |

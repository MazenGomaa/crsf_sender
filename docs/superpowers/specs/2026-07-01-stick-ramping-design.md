# crsf_sender — Smooth Stick Ramping + Custom Key Bindings

## Goal

Replace the instant-snap `axis_hold` behavior on roll, pitch, and yaw with smooth ramping (`axis_ramp_center`), and add support for custom key bindings via a JSON file. This is a CLI-only improvement on a new branch from `master`.

## Architecture

The existing action grammar in `control.py` gains one new action type (`axis_ramp_center`) that ramps toward a target on press and ramps back to center on release, both at configurable rates. Key bindings become overridable via an optional `keybindings.json` file loaded at startup. No protocol, serial, or detection changes.

## Constraints

- New branch `crsf_sender` from `master`. Do not modify `master` or `the original GUI`.
- CLI app only (no PySide6 dependency).
- Zero performance impact on the 250Hz send loop.
- Existing action types (`axis_hold`, `axis_ramp`, `set`, `toggle`, `center`, `quit`) continue to work unchanged.
- All 16 CRSF channels (1-16) are addressable in key bindings.

---

## 1. New Action Type: `axis_ramp_center`

### Grammar

```
("axis_ramp_center", channel, target_us)
```

- **channel**: 1-based CRSF channel number (1-16).
- **target_us**: microsecond value to ramp toward while the key is held (e.g. 1000 or 2000).

### Behavior

**On press (key held):** Ramp the channel toward `target_us` at `STICK_RAMP_UP_PER_SEC` CRSF units/sec. Clamp deflection to `STICK_DEFLECTION` from center (same as `axis_hold` does today). Uses `ChannelState.ramp_step()` for sub-unit accumulation (smooth stepping despite integer channel values).

**On release:** Ramp the channel back toward center (1500us / `CRSF_MID`) at `STICK_RAMP_DOWN_PER_SEC` CRSF units/sec. This replaces the instant snap-to-center that `axis_hold` uses.

### Config Values

```python
STICK_RAMP_UP_PER_SEC   = 3000   # CRSF units/sec, deflection speed while key held
STICK_RAMP_DOWN_PER_SEC = 3000   # CRSF units/sec, return-to-center speed on release
```

At 3000 units/sec, full deflection (700 CRSF units with default `STICK_DEFLECTION`) takes ~233ms. Users can tune up/down rates independently — a slower down-rate gives a "floaty" return, a faster one snaps back quickly.

## 2. Default Key Binding Changes

Roll, pitch, and yaw bindings change from `axis_hold` to `axis_ramp_center`:

```python
KEY_BINDINGS = {
    "left":  ("axis_ramp_center", 1, 1000),   # was axis_hold
    "right": ("axis_ramp_center", 1, 2000),   # was axis_hold
    "up":    ("axis_ramp_center", 2, 2000),   # was axis_hold
    "down":  ("axis_ramp_center", 2, 1000),   # was axis_hold
    "a":     ("axis_ramp_center", 4, 1000),   # was axis_hold
    "d":     ("axis_ramp_center", 4, 2000),   # was axis_hold
    # everything else unchanged:
    "w":     ("axis_ramp", 3, 2000),
    "s":     ("axis_ramp", 3, 1000),
    "space": ("center", 3),
    "1":     ("set", 5, 1000),
    "2":     ("set", 5, 2000),
    "3":     ("set", 6, 1000),
    "4":     ("set", 6, 1500),
    "5":     ("set", 6, 2000),
    "b":     ("toggle", 7, 1000, 2000),
    "t":     ("toggle", 9, 1000, 2000),
    "y":     ("toggle", 10, 1000, 2000),
    "u":     ("toggle", 11, 1000, 2000),
    "i":     ("toggle", 12, 1000, 2000),
    "esc":   ("quit",),
}
```

## 3. Custom Key Bindings via JSON

### Loading

At module load time, `config.py` checks for `keybindings.json` in the working directory:

- **File exists + valid JSON:** Replace `KEY_BINDINGS` with its contents. JSON arrays are converted to tuples.
- **File exists + bad JSON:** Print warning to stderr, fall back to hardcoded defaults.
- **File does not exist:** Use hardcoded defaults silently.

### File Format

```json
{
  "left":  ["axis_ramp_center", 1, 1000],
  "right": ["axis_ramp_center", 1, 2000],
  "w":     ["axis_ramp", 3, 2000],
  "s":     ["axis_ramp", 3, 1000],
  "space": ["center", 3],
  "1":     ["set", 5, 1000],
  "2":     ["set", 5, 2000],
  "b":     ["toggle", 7, 1000, 2000],
  "g":     ["set", 13, 2000],
  "esc":   ["quit"]
}
```

All 16 CRSF channels (1-16) are addressable. Any key name recognized by pynput can be used as a key.

### Validation

Each entry is validated:

- Action type must be one of: `axis_hold`, `axis_ramp`, `axis_ramp_center`, `set`, `toggle`, `center`, `quit`.
- Argument count must match the action type:
  - `axis_hold`: 2 args (channel, us)
  - `axis_ramp`: 2 args (channel, us)
  - `axis_ramp_center`: 2 args (channel, us)
  - `set`: 2 args (channel, us)
  - `toggle`: 3 args (channel, us_a, us_b)
  - `center`: 1 arg (channel)
  - `quit`: 0 args
- Channel numbers must be 1-16.
- Us values must be 988-2012.

Invalid entries are rejected with a stderr warning. Valid entries are kept. If all entries are invalid, fall back to hardcoded defaults entirely.

### Derived Constants

After loading (default or custom), these are recomputed:

```python
ALL_AXIS_HOLD_CHANNELS = frozenset(
    a[1] for a in KEY_BINDINGS.values() if a[0] == "axis_hold"
)
ALL_AXIS_RAMP_CENTER_CHANNELS = frozenset(
    a[1] for a in KEY_BINDINGS.values() if a[0] == "axis_ramp_center"
)
```

## 4. Changes to `apply_held` in `control.py`

### Phase 3 Addition — `axis_ramp_center` while held

Inside the existing held-key iteration, add a branch:

```
elif kind == "axis_ramp_center":
    ch, target_us = action[1], action[2]
    target_crsf = us_to_crsf(target_us)
    target_crsf = clamp to CRSF_MID +/- STICK_DEFLECTION
    cur = state.get_crsf(ch)
    step = state.ramp_step(ch, STICK_RAMP_UP_PER_SEC * dt)
    ramp cur toward target_crsf by step
    track ch in held_ramp_center_channels
```

### Phase 4 (New) — Ramp released channels to center

After the held-key loop, for each channel in `ALL_AXIS_RAMP_CENTER_CHANNELS` that is NOT in `held_ramp_center_channels`:

```
cur = state.get_crsf(ch)
if cur != CRSF_MID:
    step = state.ramp_step(ch, STICK_RAMP_DOWN_PER_SEC * dt)
    ramp cur toward CRSF_MID by step
```

The existing Phase 3 auto-center for `axis_hold` channels (snap to center) remains unchanged.

## 5. File Changes

### Modified

| File | Change |
|---|---|
| `crsf_tx/config.py` | Add `STICK_RAMP_UP_PER_SEC`, `STICK_RAMP_DOWN_PER_SEC`. Change roll/pitch/yaw bindings to `axis_ramp_center`. Add `ALL_AXIS_RAMP_CENTER_CHANNELS`. Add JSON keybinding loader with validation. |
| `crsf_tx/control.py` | Add `axis_ramp_center` branch in `apply_held` Phase 3. Add Phase 4 ramp-to-center for released `axis_ramp_center` channels. |

### New

| File | Purpose |
|---|---|
| `keybindings.example.json` | Reference file showing the default bindings in JSON format. Not loaded by the app. |

### Untouched

- `crsf_protocol.py` — no protocol changes
- `channel_state.py` — `ramp_step()` already exists, reused as-is
- `serial_link.py` — no serial changes
- `video/` — no detection changes
- `modes.py`, `cli.py`, `app.py` — no changes
- `master` and `the original GUI` branches — not touched

## 6. Tests

| Test | Verifies |
|---|---|
| `test_axis_ramp_center_ramps_up` | Channel value increases over multiple ticks, does not snap to target |
| `test_axis_ramp_center_clamps_deflection` | Channel never exceeds `CRSF_MID +/- STICK_DEFLECTION` |
| `test_axis_ramp_center_ramps_down_on_release` | After key release, channel ramps toward center, does not snap |
| `test_axis_ramp_center_reaches_center` | After enough ticks, released channel arrives exactly at `CRSF_MID` |
| `test_ramp_up_and_down_rates_independent` | Different up/down rates produce different ramp durations |
| `test_keybindings_load_valid_json` | Valid JSON file overrides default bindings |
| `test_keybindings_invalid_json_falls_back` | Malformed JSON prints warning, uses defaults |
| `test_keybindings_partial_invalid_entries` | Invalid entries rejected, valid entries kept |
| `test_keybindings_missing_file_uses_defaults` | No file present, defaults used silently |
| `test_keybindings_all_channels_addressable` | Binding to channels 13-16 works |
| `test_derived_constants_recomputed` | `ALL_AXIS_RAMP_CENTER_CHANNELS` reflects custom bindings |

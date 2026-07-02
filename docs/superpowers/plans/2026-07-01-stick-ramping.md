# crsf_sender — Smooth Stick Ramping + Custom Key Bindings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add smooth stick ramping for roll/pitch/yaw (`axis_ramp_center` action type) and custom key bindings via JSON file to the CLI drone control app.

**Architecture:** A new action type `axis_ramp_center` ramps toward a target on press and ramps back to center on release at configurable rates. Key bindings are loaded from an optional `keybindings.json` at startup, falling back to hardcoded defaults. Only two files are modified: `config.py` (new constants + JSON loader) and `control.py` (new ramp logic in `apply_held`).

**Tech Stack:** Python 3.13+, pytest, no new dependencies.

## Global Constraints

- New branch `crsf_sender` from `master`. Do not modify `master` or `the original GUI`.
- CLI app only — no PySide6 dependency.
- Existing action types (`axis_hold`, `axis_ramp`, `set`, `toggle`, `center`, `quit`) must continue to work unchanged.
- All 16 CRSF channels (1-16) are addressable in key bindings.
- `STICK_RAMP_UP_PER_SEC = 3000` (CRSF units/sec).
- `STICK_RAMP_DOWN_PER_SEC = 3000` (CRSF units/sec).
- CRSF constants: `CRSF_MIN = 172`, `CRSF_MID = 992`, `CRSF_MAX = 1811`.
- Default `STICK_DEFLECTION = 700`.
- Microsecond range: 988-2012.
- Use `python` (not `py`) to run pytest; tests are in `tests/`.

## File Structure

| File | Responsibility |
|---|---|
| `crsf_tx/config.py` | All config constants, key bindings dict, JSON loader, derived channel sets |
| `crsf_tx/control.py` | `apply_held()` — input processing including the new `axis_ramp_center` ramp-up and ramp-down |
| `tests/test_axis_ramp_center.py` | Tests for `axis_ramp_center` ramp-up, deflection clamping, ramp-down on release |
| `tests/test_keybindings.py` | Tests for JSON loading, validation, fallback, derived constants |
| `keybindings.example.json` | Reference file showing default bindings in JSON format (not loaded by the app) |

---

### Task 1: `axis_ramp_center` action type in `apply_held`

**Files:**
- Modify: `crsf_tx/config.py:26-42` (add ramp rate constants)
- Modify: `crsf_tx/config.py:120-141` (change roll/pitch/yaw bindings)
- Modify: `crsf_tx/config.py:146-153` (add `ALL_AXIS_RAMP_CENTER_CHANNELS` derived set)
- Modify: `crsf_tx/control.py:112-163` (add `axis_ramp_center` to `apply_held`)
- Create: `tests/test_axis_ramp_center.py`

**Interfaces:**
- Consumes: `ChannelState` (existing — `get_crsf`, `set_crsf`, `ramp_step`, `held_actions`, `add_held`, `remove_held`), `us_to_crsf` from `crsf_protocol`, existing config constants `STICK_DEFLECTION`, `CRSF_MID`.
- Produces: `config.STICK_RAMP_UP_PER_SEC` (int, 3000), `config.STICK_RAMP_DOWN_PER_SEC` (int, 3000), `config.ALL_AXIS_RAMP_CENTER_CHANNELS` (frozenset of 1-based channel ints). Updated `apply_held(state, dt, ramp_per_sec)` that handles `axis_ramp_center` actions.

- [ ] **Step 1: Create the branch**

```bash
git checkout master
git checkout -b crsf_sender
```

- [ ] **Step 2: Write the failing tests**

Create `tests/test_axis_ramp_center.py`:

```python
"""Tests for axis_ramp_center action type — ramp-up, deflection clamp, ramp-down."""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crsf_tx.channel_state import ChannelState
from crsf_tx.control import apply_held
from crsf_tx.crsf_protocol import CRSF_MID, us_to_crsf
from crsf_tx import config


def _make_state_with_held(key, action):
    """Create a ChannelState and add a held key with the given action."""
    state = ChannelState()
    state.add_held(key, action)
    return state


def test_axis_ramp_center_ramps_up():
    """Channel should increase over multiple ticks, not snap to target."""
    action = ("axis_ramp_center", 1, 2000)
    state = _make_state_with_held("right", action)
    initial = state.get_crsf(1)
    assert initial == CRSF_MID

    apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)
    after_one = state.get_crsf(1)
    assert after_one > CRSF_MID, "should have moved from center"

    target_crsf = us_to_crsf(2000)
    clamped_target = min(target_crsf, CRSF_MID + config.STICK_DEFLECTION)
    assert after_one < clamped_target, "should NOT have snapped to full deflection"


def test_axis_ramp_center_clamps_deflection():
    """Channel must never exceed CRSF_MID +/- STICK_DEFLECTION."""
    action = ("axis_ramp_center", 1, 2000)
    state = _make_state_with_held("right", action)
    max_val = CRSF_MID + config.STICK_DEFLECTION

    for _ in range(500):
        apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)

    assert state.get_crsf(1) <= max_val


def test_axis_ramp_center_ramps_down_on_release():
    """After key release, channel should ramp toward center, not snap."""
    action = ("axis_ramp_center", 1, 2000)
    state = _make_state_with_held("right", action)

    for _ in range(100):
        apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)
    deflected = state.get_crsf(1)
    assert deflected > CRSF_MID

    state.remove_held("right")
    apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)
    after_release = state.get_crsf(1)

    assert after_release < deflected, "should have moved back toward center"
    assert after_release > CRSF_MID, "should NOT have snapped instantly to center"


def test_axis_ramp_center_reaches_center():
    """After enough ticks with no key held, channel arrives exactly at CRSF_MID."""
    action = ("axis_ramp_center", 1, 2000)
    state = _make_state_with_held("right", action)

    for _ in range(100):
        apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)
    state.remove_held("right")

    for _ in range(500):
        apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)

    assert state.get_crsf(1) == CRSF_MID


def test_ramp_up_and_down_rates_independent():
    """Different up/down rates should produce different ramp durations."""
    original_up = config.STICK_RAMP_UP_PER_SEC
    original_down = config.STICK_RAMP_DOWN_PER_SEC
    try:
        config.STICK_RAMP_UP_PER_SEC = 6000
        config.STICK_RAMP_DOWN_PER_SEC = 1500

        action = ("axis_ramp_center", 1, 2000)
        state = _make_state_with_held("right", action)

        for _ in range(50):
            apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)
        deflected = state.get_crsf(1)

        state.remove_held("right")
        for _ in range(50):
            apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)
        after_down = state.get_crsf(1)

        distance_up = deflected - CRSF_MID
        distance_down = deflected - after_down
        assert distance_up > distance_down, (
            "faster up-rate should cover more distance than slower down-rate "
            "in the same number of ticks"
        )
    finally:
        config.STICK_RAMP_UP_PER_SEC = original_up
        config.STICK_RAMP_DOWN_PER_SEC = original_down
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `python -m pytest tests/test_axis_ramp_center.py -v`
Expected: FAIL — `AttributeError: module 'crsf_tx.config' has no attribute 'STICK_RAMP_UP_PER_SEC'`

- [ ] **Step 4: Add config constants and update bindings**

In `crsf_tx/config.py`, add after `STICK_DEFLECTION` (line 29):

```python
STICK_RAMP_UP_PER_SEC   = 3000   # stick deflection speed while key held (CRSF units/sec)
STICK_RAMP_DOWN_PER_SEC = 3000   # stick return-to-center speed on release (CRSF units/sec)
```

Change the six roll/pitch/yaw key bindings from `axis_hold` to `axis_ramp_center`:

```python
    "left":  ("axis_ramp_center", 1, 1000),
    "right": ("axis_ramp_center", 1, 2000),
    "up":    ("axis_ramp_center", 2, 2000),
    "down":  ("axis_ramp_center", 2, 1000),
    "a":     ("axis_ramp_center", 4, 1000),
    "d":     ("axis_ramp_center", 4, 2000),
```

Add after the `ALL_AXIS_HOLD_CHANNELS` definition (line 151-153):

```python
ALL_AXIS_RAMP_CENTER_CHANNELS = frozenset(
    a[1] for a in KEY_BINDINGS.values() if a[0] == "axis_ramp_center"
)
```

- [ ] **Step 5: Implement `axis_ramp_center` in `apply_held`**

In `crsf_tx/control.py`, add `axis_ramp_center` handling. The full updated `apply_held` function:

```python
def apply_held(state, dt, ramp_per_sec):
    """Apply currently-held keys to the channel state for one control tick.

    This function has four phases:

      PHASE 1 — dt clamp (SAFETY): bound dt so a stalled loop can't translate a
                large time gap into a huge throttle jump in one tick.
      PHASE 2 — stuck-stick watchdog (SAFETY): force-release any axis held longer
                than MAX_HOLD_S (a lost key-release would otherwise strand it).
      PHASE 3 — apply held axes: deflect axis_hold channels, ramp axis_ramp
                channels, ramp axis_ramp_center channels, and auto-center any
                axis_hold channel not currently held.
      PHASE 4 — ramp released axis_ramp_center channels back to center.
    """
    # PHASE 1 — clamp dt
    if dt < 0.0:
        dt = 0.0
    elif dt > config.MAX_CONTROL_DT_S:
        dt = config.MAX_CONTROL_DT_S

    now = time.monotonic()
    held = state.held_actions()          # list of (action, t_pressed)
    held_axis_channels = set()
    held_ramp_center_channels = set()

    for action, t_pressed in held:
        # PHASE 2 — watchdog
        if now - t_pressed > config.MAX_HOLD_S:
            state.drop_held_by_action(action)
            continue

        # PHASE 3 — apply
        kind = action[0]
        if kind == "axis_hold":
            ch, target_us = action[1], action[2]
            crsf_val = us_to_crsf(target_us)
            crsf_val = max(CRSF_MID - config.STICK_DEFLECTION,
                           min(CRSF_MID + config.STICK_DEFLECTION, crsf_val))
            state.set_crsf(ch, crsf_val)
            held_axis_channels.add(ch)
        elif kind == "axis_ramp":
            ch, target_us = action[1], action[2]
            target_crsf = us_to_crsf(target_us)
            cur = state.get_crsf(ch)
            step = state.ramp_step(ch, ramp_per_sec * dt)
            if target_crsf > cur:
                state.set_crsf(ch, min(target_crsf, cur + step))
            elif target_crsf < cur:
                state.set_crsf(ch, max(target_crsf, cur - step))
        elif kind == "axis_ramp_center":
            ch, target_us = action[1], action[2]
            target_crsf = us_to_crsf(target_us)
            target_crsf = max(CRSF_MID - config.STICK_DEFLECTION,
                              min(CRSF_MID + config.STICK_DEFLECTION, target_crsf))
            cur = state.get_crsf(ch)
            step = state.ramp_step(ch, config.STICK_RAMP_UP_PER_SEC * dt)
            if target_crsf > cur:
                state.set_crsf(ch, min(target_crsf, cur + step))
            elif target_crsf < cur:
                state.set_crsf(ch, max(target_crsf, cur - step))
            held_ramp_center_channels.add(ch)

    # Auto-center any axis_hold channel whose key isn't currently held.
    for ch in config.ALL_AXIS_HOLD_CHANNELS - held_axis_channels:
        state.set_us(ch, 1500)

    # PHASE 4 — ramp released axis_ramp_center channels back to center.
    for ch in config.ALL_AXIS_RAMP_CENTER_CHANNELS - held_ramp_center_channels:
        cur = state.get_crsf(ch)
        if cur != CRSF_MID:
            step = state.ramp_step(ch, config.STICK_RAMP_DOWN_PER_SEC * dt)
            if step < 1:
                step = 1
            if cur > CRSF_MID:
                state.set_crsf(ch, max(CRSF_MID, cur - step))
            else:
                state.set_crsf(ch, min(CRSF_MID, cur + step))
```

Also add `"axis_ramp_center"` to the held-key check in `make_key_handlers` — in the `on_press` function, the existing check at line 97 reads:

```python
        if kind in ("axis_hold", "axis_ramp"):
            state.add_held(name, action)
```

Change it to:

```python
        if kind in ("axis_hold", "axis_ramp", "axis_ramp_center"):
            state.add_held(name, action)
```

And in `on_release`, the existing check at line 106 reads:

```python
        if action and action[0] in ("axis_hold", "axis_ramp"):
            state.remove_held(name)
```

Change it to:

```python
        if action and action[0] in ("axis_hold", "axis_ramp", "axis_ramp_center"):
            state.remove_held(name)
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `python -m pytest tests/test_axis_ramp_center.py -v`
Expected: 5 passed

- [ ] **Step 7: Run all existing tests to verify no regressions**

Run: `python -m pytest tests/ -v`
Expected: All pass (existing detection worker tests should be unaffected).

- [ ] **Step 8: Commit**

```bash
git add crsf_tx/config.py crsf_tx/control.py tests/test_axis_ramp_center.py
git commit -m "feat: add axis_ramp_center action type for smooth stick ramping"
```

---

### Task 2: JSON key bindings loader

**Files:**
- Modify: `crsf_tx/config.py:142-155` (add loader function and call it, recompute derived sets)
- Create: `tests/test_keybindings.py`
- Create: `keybindings.example.json`

**Interfaces:**
- Consumes: `config.KEY_BINDINGS` (dict), `config.ALL_AXIS_HOLD_CHANNELS` (frozenset), `config.ALL_AXIS_RAMP_CENTER_CHANNELS` (frozenset) — all from Task 1.
- Produces: `config.load_keybindings(path: str) -> dict` — loads and validates a JSON file, returns a dict of `str -> tuple` bindings. `config.KEY_BINDINGS`, `config.ALL_AXIS_HOLD_CHANNELS`, `config.ALL_AXIS_RAMP_CENTER_CHANNELS` are updated in place at module load time if a valid file is found.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_keybindings.py`:

```python
"""Tests for JSON key bindings loader — load, validate, fallback."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crsf_tx import config


def _write_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f)


def test_keybindings_load_valid_json():
    """Valid JSON file should override default bindings."""
    bindings = {
        "x": ["set", 5, 2000],
        "z": ["axis_ramp_center", 1, 1000],
        "esc": ["quit"],
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(bindings, f)
        path = f.name
    try:
        result = config.load_keybindings(path)
        assert "x" in result
        assert result["x"] == ("set", 5, 2000)
        assert result["z"] == ("axis_ramp_center", 1, 1000)
        assert result["esc"] == ("quit",)
    finally:
        os.unlink(path)


def test_keybindings_invalid_json_falls_back(capsys):
    """Malformed JSON should print warning and return None."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        f.write("{bad json!!!")
        path = f.name
    try:
        result = config.load_keybindings(path)
        assert result is None
        captured = capsys.readouterr()
        assert "warning" in captured.err.lower() or "error" in captured.err.lower()
    finally:
        os.unlink(path)


def test_keybindings_partial_invalid_entries(capsys):
    """Invalid entries rejected, valid entries kept."""
    bindings = {
        "x": ["set", 5, 2000],
        "y": ["bogus_action", 1, 1000],
        "z": ["set", 99, 2000],
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(bindings, f)
        path = f.name
    try:
        result = config.load_keybindings(path)
        assert "x" in result
        assert "y" not in result
        assert "z" not in result
        captured = capsys.readouterr()
        assert "bogus_action" in captured.err
    finally:
        os.unlink(path)


def test_keybindings_missing_file_returns_none():
    """Non-existent file should return None (defaults used silently)."""
    result = config.load_keybindings("/nonexistent/path/keybindings.json")
    assert result is None


def test_keybindings_all_channels_addressable():
    """Binding to channels 13-16 should be accepted."""
    bindings = {
        "g": ["set", 13, 2000],
        "h": ["toggle", 14, 1000, 2000],
        "j": ["axis_ramp_center", 15, 2000],
        "k": ["set", 16, 1500],
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(bindings, f)
        path = f.name
    try:
        result = config.load_keybindings(path)
        assert len(result) == 4
        assert result["g"] == ("set", 13, 2000)
        assert result["j"] == ("axis_ramp_center", 15, 2000)
    finally:
        os.unlink(path)


def test_derived_constants_recomputed():
    """ALL_AXIS_RAMP_CENTER_CHANNELS should reflect the loaded bindings."""
    original_bindings = dict(config.KEY_BINDINGS)
    original_ramp_center = config.ALL_AXIS_RAMP_CENTER_CHANNELS
    original_hold = config.ALL_AXIS_HOLD_CHANNELS
    try:
        config.KEY_BINDINGS = {
            "x": ("axis_ramp_center", 10, 2000),
            "y": ("axis_hold", 11, 1000),
        }
        config._recompute_derived()
        assert 10 in config.ALL_AXIS_RAMP_CENTER_CHANNELS
        assert 11 in config.ALL_AXIS_HOLD_CHANNELS
        assert 1 not in config.ALL_AXIS_RAMP_CENTER_CHANNELS
    finally:
        config.KEY_BINDINGS = original_bindings
        config.ALL_AXIS_RAMP_CENTER_CHANNELS = original_ramp_center
        config.ALL_AXIS_HOLD_CHANNELS = original_hold
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_keybindings.py -v`
Expected: FAIL — `AttributeError: module 'crsf_tx.config' has no attribute 'load_keybindings'`

- [ ] **Step 3: Implement the loader and derived-constant recompute**

In `crsf_tx/config.py`, add after the imports (after line 12):

```python
import json
import sys
import os
```

Add the loader function and `_recompute_derived` after the `KEY_BINDINGS` dict (before the derived constants section):

```python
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
    ARM_CRSF = us_to_crsf(DETECTION_ARM_VALUE)
```

Replace the existing derived constants section at the bottom of the file with:

```python
# ===========================================================================
# Derived constants (computed from above, recomputed if custom bindings load)
# ===========================================================================
ARM_CRSF = us_to_crsf(DETECTION_ARM_VALUE)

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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_keybindings.py -v`
Expected: 6 passed

- [ ] **Step 5: Run all tests to verify no regressions**

Run: `python -m pytest tests/ -v`
Expected: All pass.

- [ ] **Step 6: Create `keybindings.example.json`**

Create `keybindings.example.json` in the project root:

```json
{
  "left":  ["axis_ramp_center", 1, 1000],
  "right": ["axis_ramp_center", 1, 2000],
  "up":    ["axis_ramp_center", 2, 2000],
  "down":  ["axis_ramp_center", 2, 1000],
  "a":     ["axis_ramp_center", 4, 1000],
  "d":     ["axis_ramp_center", 4, 2000],
  "w":     ["axis_ramp", 3, 2000],
  "s":     ["axis_ramp", 3, 1000],
  "space": ["center", 3],
  "1":     ["set", 5, 1000],
  "2":     ["set", 5, 2000],
  "3":     ["set", 6, 1000],
  "4":     ["set", 6, 1500],
  "5":     ["set", 6, 2000],
  "b":     ["toggle", 7, 1000, 2000],
  "t":     ["toggle", 9, 1000, 2000],
  "y":     ["toggle", 10, 1000, 2000],
  "u":     ["toggle", 11, 1000, 2000],
  "i":     ["toggle", 12, 1000, 2000],
  "esc":   ["quit"]
}
```

- [ ] **Step 7: Commit**

```bash
git add crsf_tx/config.py tests/test_keybindings.py keybindings.example.json
git commit -m "feat: add JSON key bindings loader with validation"
```

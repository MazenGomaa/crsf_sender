# ctlGUI Design — PySide6 GUI for crsf_sender

**Date:** 2026-07-06
**Branch:** `ctlGUI`
**Status:** Implemented. Merged into `master` on 2026-12-05 and the `ctlGUI` branch deleted.

> **Update 2026-12-05:** the "GUI-only branch" and "no CLI maintenance" scope
> below no longer holds. On merge the command-line version was wired back in
> as `--cli` next to the GUI; see `2026-12-05-gui-cli-merge-design.md`. The
> rest of this document is kept as the original design record.

## Motivation

The terminal UI has structural problems on Windows that cannot be fixed while
staying pynput + stdout:

1. The status line updates at 4 Hz — the readout is up to 250 ms stale.
2. Rewriting a long `\r` status line in the legacy console is slow and
   flickery; QuickEdit mode can pause stdout entirely on a stray click.
3. pynput's global low-level keyboard hook adds real input latency and
   captures keys even when the window is not focused (a safety negative).

A single-window PySide6 GUI fixes all three: Qt key events go only to the
focused window (enabling a focus-loss failsafe), and a 30 Hz repaint of
widgets replaces the terminal line.

## Decisions (agreed during brainstorming)

- **GUI-only branch.** `run.py` opens the window; `cli.py`/`modes.py` stay in
  the tree but unwired (master keeps the CLI). A Debug toggle expands an
  in-window log panel — no OS console.
- **Curated settings, persisted** to `settings.json`, loaded over `config.py`
  at startup (same pattern as the existing `keybindings.json` loader).
- **Keymap templates:** built-in presets plus user-saved profiles, selected
  from a dropdown; active template names persist in `settings.json`.
- **Layout: tabs** — Flight / Keyboard Map / Gamepad Map / Settings, with a
  collapsible log panel at the bottom and a connect toolbar on top.
- **No camera input in the main window.** If the viewer is enabled, the
  existing ffplay subprocess opens as a separate window (pygame display was
  rejected for performance; ffplay decision holds).
- **New dependency:** PySide6. Still no OpenCV / ultralytics / numpy.

## Architecture

```
Qt Main thread (GUI)          CRSFSender thread        LinkMonitor thread   GamepadPoller thread
────────────────────          ─────────────────        ──────────────────   ────────────────────
PySide6 event loop            run_crsf_sender()        parse RX frames      pygame poll @100Hz
keyPress/Release (Flight tab) apply_held + frame TX    telemetry dict       (only in gamepad mode)
30Hz QTimer: poll shared      @ negotiated rate        link-alive flag
state -> update widgets                                                     ffplay subprocess
                                                                            (optional viewer)
```

- All flight-critical modules (`control.py`, `channel_state.py`,
  `crsf_protocol.py`, `serial_link.py`, `gamepad.py`, `viewer.py`) are reused
  unchanged, with one exception noted below.
- Background threads never touch widgets; the GUI polls shared state on a
  QTimer (30 Hz).
- Window state machine: **SETUP** (toolbar enabled, not connected) →
  **CONNECTING** (ConnectWorker QThread runs open + ESP32 reset + LinkMonitor
  start + handshake) → **FLIGHT** (sender thread running, key capture active
  on the Flight tab).

### The one control.py change

The action-dispatch logic inside `control.make_key_handlers` (set / toggle /
center / arm-gate branching) is factored into a plain function:

```python
def dispatch_action(action, state, monitor) -> bool
```

which handles the tap kinds (`set`/`center`/`toggle`) and returns `False` for
axis kinds and `"quit"` — those stay caller-specific (pynput stops the
listener, the GUI calls `self.close()`, the gamepad sets the stop event).
`gamepad.apply_button_action` delegates to it too, so the arm gate exists in
exactly one place. Behavior is identical; existing tests must still pass.

## Window layout

```
┌─ crsf_sender ─────────────────────────────┐
│ [Port ▾][Baud ▾][Connect] [Viewer☑][Dbg☐]│
├──────────────────────────────────────────┤
│ ┌Flight┐┌Keyboard Map┐┌Gamepad┐┌Settings┐│
│ │ CH1 Roll     ▓▓▓▓▓░░░░░ 1500  ←/→ │ RX │
│ │ CH2 Pitch    ▓▓▓▓▓░░░░░ 1500  ↑/↓ │ RY │
│ │ CH3 Throttle ▓▓░░░░░░░░  988  W/S │ LY │
│ │ ...                                     │
│ │ RSSI -62dBm LQ 100% Bat 15.8V  ARMED   │
├──────────────────────────────────────────┤
│ ▸ Log (collapsed)                        │
└──────────────────────────────────────────┘
```

### Toolbar

- Serial port dropdown (rescans on open), baud dropdown (`BAUD_OPTIONS`),
  Connect/Disconnect button.
- Viewer checkbox + source picker (None / USB camera / OpenHD UDP / IP
  camera / generic UDP / custom URL — same choices as `cli.select_viewer_source`,
  including the Windows firewall pre-bind check for UDP).
- Debug toggle: expands the log panel and keeps it expanded on connect.
- Mode selection: keyboard (default), gamepad, auto-sweep test, handshake-only
  — the four existing run modes.
- Last-used port, baud, mode, and viewer source persist in `settings.json`
  and preselect on next launch.

### Flight tab (default)

- One row per channel CH1–CH12; rows for CH13–16 appear automatically if any
  active binding targets them. Each row: channel number + label (Roll, Pitch,
  Throttle, Yaw, Arm, AUX…), live horizontal bar, current µs value, and the
  **current bindings for that channel from the active templates** — keyboard
  keys and gamepad control side by side. Labels refresh whenever a template
  or binding changes.
- Telemetry strip below the bars: RSSI (dBm), LQ (%), SNR (dB), battery
  voltage + remaining %, flight mode — everything LinkMonitor already parses.
- Status indicators: ARM state, link health (ok/stale), tx counter + rate,
  serial error count.
- Red banner on window focus loss (and while any non-Flight tab is active).

### Keyboard Map tab

- **Template dropdown**: "Default Mode 2" (built-in, from `config.KEY_BINDINGS`
  defaults) + every profile in `keymaps/keyboard/*.json`. Selecting applies
  immediately: held keys cleared, axis channels centered (same routine as
  focus loss), then `KEY_BINDINGS` swapped and `_recompute_derived()` run.
- Bindings table: key, action type, channel, value(s), delete button per row.
- Click the key cell → "press any key…" capture grabs the next keypress and
  normalizes it via `key_capture.py` (dynamic — any key Qt can report, not a
  fixed table).
- **[Add keymap]** button → new row: capture a key, choose action type /
  channel / µs values with widgets constrained to `_validate_binding` rules
  (channel int 1–16, µs 988–2012, toggle needs two values). Duplicate-key
  assignment prompts to replace the existing binding.
- **[Save as…]** stores the table as `keymaps/keyboard/<name>.json`; edits to
  a user profile save back to its file. Built-ins are read-only — editing one
  prompts Save-as. Active template name persists in `settings.json`.

### Gamepad Map tab

Same pattern as the keyboard tab:

- Template dropdown: built-in "Default Mode 2" + `keymaps/gamepad/*.json`.
- Axes table: pygame axis index → channel, type (proportional/ramp), invert.
- Buttons table: pygame button index → action (set / toggle / center / quit —
  axis actions rejected, matching `load_gamepad_mapping`).
- Deadzone spinner (0.00–0.99). The deadzone is one live value shown both
  here and on the Settings tab (same bound setting, persisted in
  `settings.json`); applying a gamepad profile whose file contains a
  `deadzone` field overwrites it.
- **[Add keymap]** with capture-by-doing: "move an axis or press a button" —
  the poller reports which control moved. Works in SETUP too (pygame joystick
  can be polled without a serial connection).
- **[Save as…]** → `keymaps/gamepad/<name>.json`.

### Settings tab

Curated subset, grouped. Changes apply to the live config module immediately
and persist to `settings.json`.

| Group | Settings |
|---|---|
| Sticks & rates | `THROTTLE_STEP_PER_SEC`, `STICK_RAMP_UP_PER_SEC`, `STICK_RAMP_DOWN_PER_SEC`, `STICK_DEFLECTION`, `GAMEPAD_DEADZONE` |
| Safety | `REQUIRE_LINK_FOR_ARM`, `MAX_HOLD_S`, `LINK_STALE_TIMEOUT_S` |
| Connection | `ENABLE_ESP32_RESET`, `DEFAULT_RUN_RATE_HZ`, last-used port/baud |
| Video | `ENABLE_VIEWER`, `STREAM_URL`, `OPENHD_ENABLED`, `OPENHD_GROUND_IP`, `STREAM_DISPLAY_WIDTH`/`HEIGHT` |

**Explicitly excluded** (edit `config.py` if ever needed): `MAX_CONTROL_DT_S`,
`ARM_CHANNEL`/`ARM_VALUE`, `STARTUP_VALUES_US`, `SERIAL_WRITE_TIMEOUT_S`,
`RESET_PULSE_MS`, `BOOT_WAIT_S`, `HANDSHAKE_RATE_HZ`, `HANDSHAKE_TIMEOUT_S`,
`GAMEPAD_POLL_HZ`, `OPENHD_TELEMETRY_PORT`, `BAUD_OPTIONS`.

Each field shows its `config.py` default; a per-group "Reset to defaults"
restores them.

### Log panel

- Collapsible pane at the bottom; expanded when the Debug toggle is on.
- Captures everything the control core writes to stdout/stderr (handshake
  progress, serial errors, arm-blocked messages, binding validation warnings)
  via a stream redirector that appends to the panel through a Qt signal
  (thread-safe) — critical because a windowed .exe has no console and writes
  to a closed stream would otherwise raise.

## Persistence files

| File | Contents | Written by |
|---|---|---|
| `settings.json` | curated settings + last-used port/baud/mode/viewer + active template names | Settings tab, toolbar |
| `keymaps/keyboard/<name>.json` | keyboard profile, same schema `load_keybindings` validates | Keyboard Map tab |
| `keymaps/gamepad/<name>.json` | gamepad profile, same schema `load_gamepad_mapping` validates | Gamepad Map tab |
| `keybindings.json`, `gamepad_mapping.json` (legacy, repo root) | still honored at startup for master compatibility; imported as a "Custom (legacy)" template if present | read-only |

All files live next to the executable (repo root in dev). Invalid JSON is
reported in the log panel and ignored — defaults stay; never a crash.

## Safety rules

1. **Key capture is active only while the Flight tab is showing.** Typing in
   any other tab can never move a channel.
2. Switching away from the Flight tab, losing window focus, or applying a
   template mid-session all run the same routine: clear held keys, center
   axis channels, leave throttle unchanged.
3. `isAutoRepeat()` events ignored on both press and release.
4. Arm gate unchanged: `REQUIRE_LINK_FOR_ARM` blocks arming without a healthy
   link + seen RADIO_ID; disarm always allowed. Disarming still forces
   throttle to 988.
5. Quit paths (Esc binding, gamepad quit button, window ✕) all route through
   `MainWindow.close()` so `closeEvent` cleanup always runs: stop threads,
   join with timeout, `QApplication.processEvents()`, safe-shutdown frames,
   close port, kill ffplay.
6. Keyboard-map edits cannot produce an invalid binding — the editor widgets
   enforce the same constraints as `_validate_binding` before a row is
   accepted.

## Known pitfalls carried over from the original GUI (fresh code, learned lessons)

1. Ignore `isAutoRepeat()` on press AND release, else held sticks flutter.
2. Focus-loss failsafe: clear held, center axes, keep throttle.
3. Quit via `self.close()`, not just `event.accept()`.
4. Serial connect on a QThread; on error the worker closes port and stops
   monitor itself.
5. `closeEvent`: stop threads → wait → `processEvents()` → teardown.
6. QTimer polling only; threads never touch widgets.
7. Keep `timeBeginPeriod(1)` on Windows for sender pacing.
8. Windowed .exe has no stdout — every core print must route to the log panel.
9. ffplay (not pygame, not Qt) renders video, in its own window.
10. New for ctlGUI: key mapping must be dynamic (user-editable bindings), not
    a hardcoded Qt-key table.

## File structure

```
crsf_tx/
  settings.py          — settings.json load/save; apply-over-config at startup
  gui/
    __init__.py
    main_window.py     — MainWindow, SETUP→CONNECTING→FLIGHT, toolbar, tab host
    flight_tab.py      — channel bars + binding labels + telemetry strip
    keymap_tab.py      — keyboard map editor
    gamepad_tab.py     — gamepad map editor
    settings_tab.py    — curated settings form
    log_panel.py       — collapsible log + stdout/stderr router
    key_capture.py     — Qt key normalization + flight key dispatch
    templates.py       — template discovery/save/apply for both input kinds
    workers.py         — ConnectWorker QThread
```

Modified: `run.py` / `__main__.py` (launch GUI), `app.py` (gains `main_gui()`),
`control.py` (dispatch_action factoring only), `requirements` + build scripts
(add PySide6). Unchanged: everything else.

## Error handling

- Connect failure → message dialog, back to SETUP.
- Serial write errors → log panel; sender keeps running.
- Stale link → status strip red; arm blocked.
- Invalid settings/template JSON → warning in log, value/file ignored.
- ffplay exit/crash → logged; Reopen button in toolbar; control unaffected.

## Testing

Existing 52 tests stay green. New tests (pytest, no hardware, no QApplication):

- settings.json roundtrip; override precedence (file over config defaults);
  unknown/invalid keys ignored with warning.
- Template discovery, save, apply; built-ins read-only; legacy files imported.
- Key normalization (`key_capture`) with fake Qt-like event objects.
- Binding-editor validation mirrors `_validate_binding` acceptance/rejection.
- Reverse channel→bindings map that feeds the Flight tab labels.
- Clear-held/center-axes routine (tab switch, focus loss, template apply).
- `dispatch_action` parity: same state mutations as the old inline handlers
  (arm gate, disarm-forces-throttle, toggle nearest-value logic).

## Non-goals

- No detection, OpenCV, ultralytics, numpy (unchanged rule).
- No video rendering inside the main window — ffplay stays separate.
- No MAVLink (Tier 4 telemetry remains deferred).
- No CLI maintenance on this branch — master keeps it.

# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

**Project state lives in `docs/PROJECT_STATE.md`.** Read it at the start of a session and update it (then commit and push) at the end. Keep project state there, not only in Claude's local memory, so the repo and every copy of it carry it.

## Privacy rules (apply to every commit and every push)

Never commit, in any file, commit message or branch:

1. Secrets: API/bot tokens, passwords, keys, keystores (.jks/.keystore), certificates, .env files, Wi-Fi credentials. Secrets live only in an ignored file (e.g. secrets.h, .env, local.properties) with a committed `*.example` copy holding placeholders. Not in docs, plans, logs or test files either.
2. The owner's personal email. Commits must use the GitHub noreply address: check `git config user.email` ends in `@users.noreply.github.com` before the first commit of a session. Teammates' emails stay out of files.
3. Local machine details: Windows user folder paths (`C:\Users\<name>\...`, `/c/Users/<name>/...`), PC name and model, OS details, tracebacks with full paths. Use repo-relative paths in docs.
4. Device identifiers: phone model, serial numbers (instruments, USB, VISA strings), unit UIDs, MAC/IP addresses.
5. Phone numbers, home address, or other personal data of anyone.
6. Claude and tool files: `.claude/` (settings, memory), session notes, chat logs. In a public repo CLAUDE.md is committed only if the owner says so. Ask the owner before adding Claude co-author lines in a repo they say had no AI involved.
7. Build outputs and caches (`*.pyc`, `__pycache__`, `build/`, `.pio/`, `Debug/`, `Release/`, IDE files): they carry local paths. Keep `.gitignore` covering them and the secrets files.

Before every push (and before any repo goes public) check what is leaving:

- `git log @{u}..HEAD --format='%h %an <%ae> | %cn <%ce>'` and `git diff @{u}..HEAD` (for a first push or a new branch, check all of it).
- Scan with `git grep -nIiE "users[/\\\\][a-z]+|@gmail|password *=|token *=|api[_-]?key|BEGIN .*PRIVATE KEY|\+[0-9]{2} ?[0-9]{3}"` over the current files, and the same with `git log -p` over the commits being pushed.
- Any hit: stop, show the owner, do not push. Going public needs a full-history scan of every branch and tag first.

If a secret was ever pushed: tell the owner at once; the fix is to revoke/rotate it, then clean history (with the owner's OK).

## Project Overview

Standalone laptop-based drone RC control: keyboard/gamepad input drives a CRSF transmitter via an ESP32 ExpressLRS module over serial. Optional ffplay video viewer for drones with cameras. No detection, no OpenCV, no YOLO.

Two front ends over one core: the GUI (default, a single PySide6 window) and the command-line version (`--cli`: terminal menus via `cli.py`, run modes and terminal telemetry via `modes.py`, keyboard via pynput, no Qt). Both load `settings.json` and the active keymap templates through `app.load_user_config()`. The GUI was developed on the `ctlGUI` branch, merged into `master` on 2026-12-05, and the branch deleted; `master` is the only branch. The repo is public on GitHub (CLAUDE.md is committed by the owner's choice); the code is under the MIT license. **The project is finished (2026-12-05):** no further work is planned unless the owner reopens it.

## Architecture

```
Qt Main thread (GUI)       CRSFSender thread      LinkMonitor thread   GamepadPoller thread
────────────────────       ─────────────────      ──────────────────   ────────────────────
PySide6 event loop         run_crsf_sender()      parse RX frames      pygame poll @100Hz
key events (Flight tab)    apply_held + frame TX  telemetry dict       (gamepad mode only)
30Hz QTimer -> widgets     @ negotiated rate      link-alive flag      ffplay = subprocess
```

The command-line version replaces the Qt main thread with startup menus, a pynput keyboard listener and a terminal status line; the sender, monitor and gamepad threads are the same.

Display and control are fully decoupled. In the GUI, Qt drives keyboard input directly (no pynput in the GUI path); gamepad uses pygame. Video uses ffplay (hardware-accelerated SDL2 window, separate from the main window). Telemetry is shown in the Flight tab.

## Package Structure

```
crsf_tx/
  __init__.py        — package metadata, __version__
  __main__.py        — entry point (python -m crsf_tx → GUI, --cli → command line)
  cli_entry.py       — command-line entry point (also the crsf_sender-cli build script)
  config.py          — all user-tunable settings + key bindings + derived constants
  crsf_protocol.py   — CRSF wire protocol + telemetry frame parsers. Zero deps.
  channel_state.py   — thread-safe RC channel state + ramp accumulator
  serial_link.py     — ESP32 reset + background telemetry monitor
  control.py         — input handling, apply_held, send loop, dispatch_action
  gamepad.py         — gamepad/joystick input via pygame
  viewer.py          — ffplay subprocess launcher + OpenHD registration
  modes.py           — command-line run modes (keyboard/gamepad/test/handshake) + terminal telemetry
  cli.py             — command-line startup menus
  app.py             — main() (CLI), main_gui() (GUI), load_user_config() (shared)
  settings.py        — settings.json load/apply/save (curated config overrides + ui-state)
  gui/
    __init__.py      — GUI subpackage
    main_window.py   — MainWindow, SETUP→CONNECTING→FLIGHT, toolbar, tabs, teardown
    flight_tab.py    — channel bars + per-channel binding labels + telemetry strip
    keymap_tab.py    — keyboard map editor (capture, add/delete, templates)
    gamepad_tab.py   — gamepad map editor (capture-by-doing, deadzone, templates)
    settings_tab.py  — curated settings form, live apply + reset-to-defaults
    help_tab.py      — in-app reference: options, action types, settings, acronyms
    log_panel.py     — QtLogRouter (stdout/stderr → signal) + LogPanel widget
    key_capture.py   — dynamic Qt key naming, FlightKeyMixin, focus_loss_actions
    templates.py     — keymap template store (builtin / keymaps/*.json / legacy)
    workers.py       — ConnectWorker QThread
```

## Design History (docs/superpowers/)

Each feature has a design spec (`specs/`, the why and what) and an implementation plan (`plans/`, task-by-task how). Read the relevant spec before changing a feature's behavior.

| Date | Spec | Plan | What it covers |
|---|---|---|---|
| 2026-07-01 | `specs/2026-07-01-crsf_sender-design.md` | `plans/2026-07-01-crsf_sender.md` | Smooth stick ramping + custom key bindings |
| 2026-07-01 | `specs/2026-07-01-gamepad-design.md` | `plans/2026-07-01-gamepad.md` | Gamepad input via pygame, mapping, deadzone |
| 2026-07-02 | `specs/2026-07-02-crsf_sender-separation-design.md` | `plans/2026-07-02-crsf_sender-separation.md` | Split from the `the original project` repo: control only, no OpenCV/YOLO |
| 2026-07-06/07 | `specs/2026-07-06-ctlgui-design.md` | `plans/2026-07-07-ctlgui.md` | PySide6 single-window GUI, settings, keymap templates (built on `ctlGUI`, merged 2026-12-05) |
| 2026-12-05 | `specs/2026-12-05-gui-cli-merge-design.md` | none | Merge into `master`: keep the command-line version as `--cli`, shared config, two builds, MIT license |

## Running

```bash
pip install pyserial pynput pygame PySide6
python run.py
```

`python run.py` (or `python -m crsf_tx`) opens the GUI; add `--cli` for the command-line version (`run.py --cli` does not install PySide6). `build.bat`/`build.sh` produce both `dist/crsf_sender` (windowed GUI) and `dist/crsf_sender-cli` (console, PySide6 excluded). Persistence: `settings.json` and `keymaps/<kind>/<name>.json`, both next to the executable (repo root in dev). Both are tracked in git (along with `crsf_sender.spec`, the GUI build spec) so a fresh clone restores the owner's working state; commit changes to them deliberately.

## Key Configuration (crsf_tx/config.py)

| Constant | Default | Meaning |
|---|---|---|
| `ARM_CHANNEL` | `5` | Channel that must be armed (AUX1) |
| `ARM_VALUE` | `2000` | us value meaning "armed" |
| `ENABLE_VIEWER` | `True` | Master switch for ffplay viewer |
| `REQUIRE_LINK_FOR_ARM` | `True` | Block arming unless link healthy |

## GUI Settings and Templates (Settings tab)

`crsf_tx/settings.py` defines the curated subset of `config.py` the Settings tab can edit (`TUNABLE_KEYS`): stick rates (`THROTTLE_STEP_PER_SEC`, `STICK_RAMP_UP/DOWN_PER_SEC`, `STICK_DEFLECTION`, `GAMEPAD_DEADZONE`), safety (`REQUIRE_LINK_FOR_ARM`, `MAX_HOLD_S`, `LINK_STALE_TIMEOUT_S`), connection (`ENABLE_ESP32_RESET`, `DEFAULT_RUN_RATE_HZ`), and video (`ENABLE_VIEWER`, `STREAM_URL`, `OPENHD_ENABLED`, `OPENHD_GROUND_IP`, `STREAM_DISPLAY_WIDTH/HEIGHT`). Everything else in `config.py` (arm channel/value, startup values, protocol timings) is intentionally code-only.

Keymap templates (`crsf_tx/gui/templates.py`) are the built-in "Default Mode 2" (from `config.DEFAULT_KEY_BINDINGS` / `DEFAULT_GAMEPAD_*`, captured before any legacy JSON override), user profiles under `keymaps/keyboard/*.json` and `keymaps/gamepad/*.json`, and legacy root `keybindings.json` / `gamepad_mapping.json` shown as "Custom (legacy)".

## Telemetry Tiers

1. Channel echo — always available (RC channel values being sent)
2. CRSF Link Statistics — RSSI, LQ, SNR from ELRS module (frame 0x14)
3. CRSF Sensors — battery, GPS, attitude, flight mode (frames 0x08, 0x02, 0x1E, 0x21)

## Tests

```bash
python -m pytest tests/ -v
```

## Dependencies

- `pyserial` — serial communication with ESP32
- `pynput` — keyboard input (command-line version only; the GUI's `crsf_tx/gui/key_capture.py` drives keys via Qt directly, no pynput)
- `pygame` — gamepad input
- `PySide6` — GUI window, widgets, QThread workers
- `ffmpeg` + `ffplay` (optional) — video display; run `python get_ffmpeg.py` to download, or place in project root

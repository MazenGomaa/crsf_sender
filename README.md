# crsf_sender

> **Note:** This project was built by [Claude](https://claude.com/claude-code) (Anthropic's Claude Code), working iteratively with the project owner across design, implementation, review, and fixes, feel free to add your own tests and verification.

**Status:** finished (2026-12-05). No further work is planned. Some parts were never tested on real hardware; see "Not verified" in [`docs/PROJECT_STATE.md`](docs/PROJECT_STATE.md).

Standalone laptop-based RC control app: keyboard or gamepad input drives a CRSF transmitter via an ESP32 ExpressLRS module over serial. Optional hardware-accelerated video viewer (ffplay) for control with cameras.

It comes in two versions that share the same control core, settings and key bindings:

- **GUI** (default): a single PySide6 window with live channel bars, telemetry and map editors.
- **Command line** (`--cli`): terminal menus and a terminal status line. No Qt needed, handy on headless or minimal machines.

## Features

- **Single-window GUI**: five tabs (Flight, Keyboard Map, Gamepad Map, Settings, Help), color-coded channel bars, a built-in reference for every option
- **Command-line version**: the same control in a terminal, with a live status line for channels, link and telemetry
- **Keyboard & Gamepad control**: smooth stick ramps, fully editable key/axis/button bindings with named templates
- **CRSF/ExpressLRS**: 16-channel RC protocol, auto-negotiated update rate
- **Video viewer**: USB cameras, OpenHD UDP/RTP, RTSP, generic streams via ffplay (SDL2 hardware-accelerated, low-latency tuned)
- **CRSF Telemetry**: link stats (RSSI, LQ, SNR), battery, GPS, attitude, flight mode
- **Pre-arm safety gate**: arming blocked unless the radio link is alive
- **Focus-loss failsafe** (GUI): alt-tab or window-switch clears held keys and centers sticks
- **Stuck-stick watchdog**: auto-centers axes if a key release is missed
- **Cross-platform**: Windows and Linux

## Installation

```bash
git clone https://github.com/MazenGomaa/crsf_sender.git
cd crsf_sender
pip install -r requirements.txt
```

Or let `run.py` install what's missing automatically (see Quick Start). For the video viewer, also grab ffmpeg/ffplay:

```bash
python get_ffmpeg.py
```

(or place `ffmpeg.exe`/`ffplay.exe` in the project root yourself).

## Quick Start

```bash
python run.py           # GUI
python run.py --cli     # command-line version
```

Missing dependencies are installed automatically on first run (the command-line version skips PySide6). Or install manually and run the package directly:

```bash
pip install pyserial pynput pygame PySide6
python -m crsf_tx           # GUI
python -m crsf_tx --cli     # command-line version
```

## Using the GUI

1. Plug in the ESP32 TX module. In the toolbar, pick its **Port** (⟳ rescans) and **Baud** (115200 default).
2. Pick a **Mode** (Keyboard, Gamepad, Auto-sweep test, or Handshake only) and optionally a **Viewer** source.
3. Click **Connect**. The window shows CONNECTING while it resets the module and handshakes, then FLIGHT once frames are streaming.
4. On the **Flight** tab, arm with the bound key/button once the link status reads "link ok" (arming is blocked otherwise). Fly. Disarm drops throttle to minimum automatically.
5. Click **Disconnect** (or Esc / quit) to stop cleanly. Safe-shutdown frames are sent before the port closes.

The full walkthrough, every setting, every action type, and an acronym glossary (RSSI, LQ, SNR, CRSF, ELRS, OpenHD, µs scale, etc.) are in the in-app **Help** tab.

### Tabs

- **Flight**: a header row (Channel / Bar / Value / Keyboard / Gamepad) above live channel bars (CH1-12, more if mapped), color-coded (red Roll, green Pitch, orange Throttle, blue Yaw, purple AUX), each row showing its current keyboard keys and gamepad controls. Below: a telemetry strip (RSSI/LQ/SNR, battery, flight mode) and ARM/link/tx-rate status. Keyboard control is active only on this tab; switching away or losing window focus clears held keys and centers the sticks (throttle holds). The tab scrolls if the window is smaller than its content.
- **Keyboard Map / Gamepad Map**: template dropdown (built-in "Default Mode 2", your saved profiles under `keymaps/`, plus legacy `keybindings.json` / `gamepad_mapping.json` as "Custom (legacy)"). Channel columns are dropdowns showing names (`3 (Throttle)`), value columns are labeled by what they mean (`Value (µs)` / `Toggle 2nd (µs)`) and gray out when the selected action doesn't use them. "Add keymap" captures a key (or detects a moved axis / pressed button), "Save as…" stores a named profile. Built-ins are read-only.
- **Settings**: stick rates, safety toggles, connection and viewer options. Changes apply immediately and persist to `settings.json`. Scrolls if needed.
- **Help**: full reference: quick start, every toolbar/tab control, all seven action types explained (including the ramp-vs-hold-vs-center distinction), templates, gamepad axis types, every setting with its default, the safety systems, and an acronym glossary.

The **Viewer** toolbar control is a dropdown: picking a kind opens its detail dialog (camera list, URL) and the chosen source shows as a tooltip. The **Debug** toggle at the far right of the toolbar opens the log panel. Video opens in a separate ffplay window; closing it never disconnects control, and a **Reopen viewer** button brings it back. Gamepad map changes take effect on the next connect.

## Using the command-line version

```bash
python run.py --cli
```

1. Pick the serial port and baud rate from the numbered menus.
2. The module is reset and the handshake runs; the negotiated rate is printed.
3. Pick a mode: keyboard/gamepad control, auto-sweep test, or handshake only. For control, pick keyboard or gamepad input, then optionally a video source and its resolution.
4. Fly. A status line in the terminal shows channels, arm state, link, tx rate and telemetry.
5. Press **Esc** in keyboard mode, or **Ctrl+C** in any mode, to stop. Safe-shutdown frames are sent before the port closes.

The command-line version uses the same `settings.json` and active keymap templates as the GUI, so set things up once in the GUI and both versions behave the same. Keyboard input uses pynput, which captures keys globally: on Linux it needs an X11 session (Wayland restricts it).

## Video Viewer

The optional video viewer uses **ffplay** for hardware-accelerated display, tuned for low latency (no internal buffering, near-zero probe time, drop-late-frames instead of queueing). A USB camera typically shows in well under 200 ms.

Supported video sources:
- **USB camera**: auto-scans via ffmpeg dshow (Windows) / v4l2 (Linux)
- **OpenHD WiFi**: UDP/RTP with automatic ground-station registration
- **IP camera**: RTSP or HTTP streams
- **Generic UDP**: plain UDP streams

## Key Bindings (default)

| Key | Action |
|-----|--------|
| Arrow keys | Roll / Pitch |
| W / S | Throttle up / down |
| A / D | Yaw left / right |
| Space | Throttle center |
| 1 / 2 | Disarm / Arm |
| 3 | AUX4 toggle |
| Esc | Quit |

Edit bindings in the GUI's Keyboard Map tab (capture a key, save as a named profile), or drop a legacy `keybindings.json` in the project root; it shows up as "Custom (legacy)" in the template dropdown. See `config.py` for the action grammar.

## Gamepad

Supports any SDL2-compatible gamepad (PS4, PS5, Xbox, etc.). Mode 2 layout by default.

Edit mappings in the GUI's Gamepad Map tab (detect an axis/button by moving it, save as a named profile), or drop a legacy `gamepad_mapping.json` in the project root. See `config.py` for the axis/button schema.

## Settings and Profiles

`settings.json` and `keymaps/<keyboard|gamepad>/<name>.json` live next to the executable (the repo root when running from source). Both versions read them at startup; the GUI writes them.

## Dependencies

| Package | Purpose |
|---------|---------|
| `pyserial` | Serial communication with ESP32 |
| `pynput` | Keyboard input in the command-line version (the GUI uses Qt directly) |
| `pygame` | Gamepad input |
| `PySide6` | GUI window, widgets, threading (not needed for `--cli`) |
| `ffmpeg` + `ffplay` | Video display (optional) |

## Building Standalone Executables

```bash
pip install pyinstaller

# Windows
build.bat

# Linux
chmod +x build.sh
./build.sh
```

This builds two executables:

- `dist/crsf_sender/crsf_sender`: the GUI, built `--windowed` (no console). Output that would go to a terminal shows in the Debug log panel.
- `dist/crsf_sender-cli/crsf_sender-cli`: the command-line version, a console build without PySide6.

If `ffmpeg.exe` and `ffplay.exe` are in the project root, they are bundled into both automatically.

## Documentation

- In-app **Help** tab: the user reference for every control, setting and acronym.
- `docs/PROJECT_STATE.md`: where the project stands, what is not verified yet, and a short history.
- `docs/superpowers/specs/`: design records, one per feature (stick ramping and key bindings, gamepad, the split from the original project, the GUI, and the GUI + command-line merge).
- `docs/superpowers/plans/`: the step-by-step implementation plans that went with them.

## Tests

```bash
python -m pytest tests/ -v
```

## License

[MIT](LICENSE)

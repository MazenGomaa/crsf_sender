# crsf_sender

Standalone laptop-based drone RC control: keyboard or gamepad input drives a CRSF transmitter via an ESP32 ExpressLRS module over serial. Optional hardware-accelerated video viewer (ffplay) for FPV drones with cameras.

No detection, no OpenCV, no YOLO. Pure control.

This is the `ctlGUI` branch: the app opens a single PySide6 window instead of the terminal menus.

## Features

- **Keyboard & Gamepad control** — smooth stick ramps, configurable key bindings
- **CRSF/ExpressLRS** — 16-channel RC protocol, auto-negotiated update rate
- **Video viewer** — USB cameras, OpenHD UDP/RTP, RTSP, generic streams via ffplay (SDL2 hardware-accelerated)
- **CRSF Telemetry** — link stats (RSSI, LQ, SNR), battery, GPS, attitude, flight mode displayed in the Flight tab
- **Pre-arm safety gate** — arming blocked unless radio link is alive
- **Stuck-stick watchdog** — auto-centers axes if key-release is missed
- **Cross-platform** — Windows and Linux

## Quick Start

```bash
python run.py
```

Missing dependencies are installed automatically on first run. Or install manually:

```bash
pip install pyserial pynput pygame PySide6
python -m crsf_tx
```

The window opens with a toolbar: pick the serial port, baud rate, mode, and viewer source, then click Connect.

## GUI (ctlGUI branch)

One window, four tabs:

- **Flight** — live channel bars (CH1-12, more if mapped) with each channel's
  current keyboard keys and gamepad controls, telemetry strip (RSSI/LQ/SNR,
  battery, flight mode), ARM/link status. Keyboard control is active only on
  this tab; switching away or losing window focus clears held keys and
  centers the sticks (throttle holds).
- **Keyboard Map / Gamepad Map** — template dropdown (built-in "Default
  Mode 2", your saved profiles under `keymaps/`, plus legacy
  `keybindings.json` / `gamepad_mapping.json` as "Custom (legacy)").
  "Add keymap" captures a key (or detects a moved axis / pressed button),
  "Save as…" stores a named profile. Built-ins are read-only.
- **Settings** — stick rates, safety toggles, connection and viewer options.
  Changes apply immediately and persist to `settings.json`.

The Debug toolbar toggle opens the log panel (everything that used to print
to the terminal). Video still opens in the separate ffplay window when a
viewer source is selected. Gamepad map changes take effect on the next
connect.

## Video Viewer

The optional video viewer uses **ffplay** for hardware-accelerated display. To download ffmpeg + ffplay:

```bash
python get_ffmpeg.py
```

Or place `ffmpeg.exe` and `ffplay.exe` in the project root.

Supported video sources:
- **USB camera** — auto-scans via ffmpeg dshow (Windows) / v4l2 (Linux)
- **OpenHD WiFi** — UDP/RTP with automatic ground-station registration
- **IP camera** — RTSP or HTTP streams
- **Generic UDP** — plain UDP streams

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

Edit bindings in the Keyboard Map tab (capture a key, save as a named profile), or drop a legacy `keybindings.json` in the project root — it shows up as "Custom (legacy)" in the template dropdown. See `config.py` for the action grammar.

## Gamepad

Supports any SDL2-compatible gamepad (PS4, PS5, Xbox, etc.). Mode 2 layout by default.

Edit mappings in the Gamepad Map tab (detect an axis/button by moving it, save as a named profile), or drop a legacy `gamepad_mapping.json` in the project root. See `config.py` for the axis/button schema.

## Dependencies

| Package | Purpose |
|---------|---------|
| `pyserial` | Serial communication with ESP32 |
| `pynput` | Keyboard input (legacy CLI path only; the GUI uses Qt directly) |
| `pygame` | Gamepad input |
| `PySide6` | GUI window, widgets, threading |
| `ffmpeg` + `ffplay` | Video display (optional) |

## Building Standalone Executable

```bash
pip install pyinstaller

# Windows
build.bat

# Linux
chmod +x build.sh
./build.sh
```

Output is in `dist/crsf_sender/`. If `ffmpeg.exe` and `ffplay.exe` are in the project root, they are bundled automatically. The build is `--windowed` (no console) — everything that used to print to a terminal shows up in the Debug log panel instead.

## Tests

```bash
python -m pytest tests/ -v
```

## License

MIT

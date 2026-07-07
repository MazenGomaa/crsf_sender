# crsf_sender

Standalone laptop-based drone RC control: keyboard or gamepad input drives a CRSF transmitter via an ESP32 ExpressLRS module over serial. Optional hardware-accelerated video viewer (ffplay) for FPV drones with cameras.

No detection, no OpenCV, no YOLO. Pure control.

This is the `ctlGUI` branch: the app opens a single PySide6 window instead of the terminal menus.

## Features

- **Single-window GUI** — five tabs (Flight, Keyboard Map, Gamepad Map, Settings, Help), color-coded channel bars, a built-in reference for every option
- **Keyboard & Gamepad control** — smooth stick ramps, fully editable key/axis/button bindings with named templates
- **CRSF/ExpressLRS** — 16-channel RC protocol, auto-negotiated update rate
- **Video viewer** — USB cameras, OpenHD UDP/RTP, RTSP, generic streams via ffplay (SDL2 hardware-accelerated, low-latency tuned)
- **CRSF Telemetry** — link stats (RSSI, LQ, SNR), battery, GPS, attitude, flight mode displayed in the Flight tab
- **Pre-arm safety gate** — arming blocked unless radio link is alive
- **Focus-loss failsafe** — alt-tab or window-switch clears held keys and centers sticks
- **Stuck-stick watchdog** — auto-centers axes if key-release is missed
- **Cross-platform** — Windows and Linux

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
python run.py
```

Missing dependencies are installed automatically on first run. Or install manually:

```bash
pip install pyserial pynput pygame PySide6
python -m crsf_tx
```

## How to Use

1. Plug in the ESP32 TX module. In the toolbar, pick its **Port** (⟳ rescans) and **Baud** (115200 default).
2. Pick a **Mode** — Keyboard, Gamepad, Auto-sweep test, or Handshake only — and optionally a **Viewer** source.
3. Click **Connect**. The window shows CONNECTING while it resets the module and handshakes, then FLIGHT once frames are streaming.
4. On the **Flight** tab, arm with the bound key/button once the link status reads "link ok" (arming is blocked otherwise). Fly. Disarm drops throttle to minimum automatically.
5. Click **Disconnect** (or Esc / quit) to stop cleanly — safe-shutdown frames are sent before the port closes.

The full walkthrough, every setting, every action type, and an acronym glossary (RSSI, LQ, SNR, CRSF, ELRS, OpenHD, µs scale, etc.) are in the in-app **Help** tab.

## GUI (ctlGUI branch)

One window, five tabs:

- **Flight** — a header row (Channel / Bar / Value / Keyboard / Gamepad) above live channel bars (CH1-12, more if mapped), color-coded like the original GUI (red Roll, green Pitch, orange Throttle, blue Yaw, purple AUX), each row showing its current keyboard keys and gamepad controls. Below: a telemetry strip (RSSI/LQ/SNR, battery, flight mode) and ARM/link/tx-rate status. Keyboard control is active only on this tab; switching away or losing window focus clears held keys and centers the sticks (throttle holds). The tab scrolls if the window is smaller than its content.
- **Keyboard Map / Gamepad Map** — template dropdown (built-in "Default
  Mode 2", your saved profiles under `keymaps/`, plus legacy
  `keybindings.json` / `gamepad_mapping.json` as "Custom (legacy)").
  Channel columns are dropdowns showing names (`3 (Throttle)`), value columns
  are labeled by what they actually mean (`Value (µs)` / `Toggle 2nd (µs)`)
  and gray out when the selected action doesn't use them, and the delete
  column is labeled "Delete". "Add keymap" captures a key (or detects a
  moved axis / pressed button), "Save as…" stores a named profile. Built-ins
  are read-only.
- **Settings** — stick rates, safety toggles, connection and viewer options.
  Changes apply immediately and persist to `settings.json`. Scrolls if needed.
- **Help** — full reference: quick start, every toolbar/tab control, all
  seven action types explained (including the ramp-vs-hold-vs-center
  distinction), templates, gamepad axis types, every setting with its
  default, the safety systems, and an acronym glossary.

The **Viewer** toolbar control is a dropdown (like Mode/Baud) — picking a kind opens its detail dialog (camera list, URL) and the chosen source shows as a tooltip. The **Debug** toggle sits at the far right of the toolbar and opens the log panel (everything that used to print to the terminal). Video opens in a separate ffplay window when a viewer source is selected — closing that window never disconnects control, and a **Reopen viewer** button brings it back. Gamepad map changes take effect on the next connect. The window has a 720×420 minimum size so the toolbar never hides items behind the overflow chevron.

## Video Viewer

The optional video viewer uses **ffplay** for hardware-accelerated display, tuned for low latency (no internal buffering, near-zero probe time, drop-late-frames instead of queueing) — a USB camera typically shows in well under 200ms. To download ffmpeg + ffplay:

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

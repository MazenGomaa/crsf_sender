# crsf_sender

> **Note:** This project was built by [Claude](https://claude.com/claude-code) (Anthropic's Claude Code), working iteratively with the project owner across design, implementation, review, and fixes.


Standalone laptop-based drone RC control: keyboard or gamepad input drives a CRSF transmitter via an ESP32 ExpressLRS module over serial. Optional hardware-accelerated video viewer (ffplay) for FPV drones with cameras.

No detection, no OpenCV, no YOLO. Pure control.

## Features

- **Keyboard & Gamepad control** — smooth stick ramps, configurable key bindings
- **CRSF/ExpressLRS** — 16-channel RC protocol, auto-negotiated update rate
- **Video viewer** — USB cameras, OpenHD UDP/RTP, RTSP, generic streams via ffplay (SDL2 hardware-accelerated)
- **CRSF Telemetry** — link stats (RSSI, LQ, SNR), battery, GPS, attitude, flight mode displayed in terminal
- **Pre-arm safety gate** — arming blocked unless radio link is alive
- **Stuck-stick watchdog** — auto-centers axes if key-release is missed
- **Cross-platform** — Windows and Linux

## Quick Start

```bash
python run.py
```

Missing dependencies are installed automatically on first run. Or install manually:

```bash
pip install pyserial pynput pygame
python -m crsf_tx
```

Follow the prompts: serial port, baud rate, mode, input method, video source, resolution.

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

Custom bindings: create `keybindings.json` in the project root. See `config.py` for the action grammar.

## Gamepad

Supports any SDL2-compatible gamepad (PS4, PS5, Xbox, etc.). Mode 2 layout by default.

Custom mappings: create `gamepad_mapping.json` in the project root. See `config.py` for the axis/button schema.

## Dependencies

| Package | Purpose |
|---------|---------|
| `pyserial` | Serial communication with ESP32 |
| `pynput` | Keyboard input (keyboard mode) |
| `pygame` | Gamepad input only |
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

Output is in `dist/crsf_sender/`. If `ffmpeg.exe` and `ffplay.exe` are in the project root, they are bundled automatically.

## Tests

```bash
python -m pytest tests/ -v
```

## License

MIT

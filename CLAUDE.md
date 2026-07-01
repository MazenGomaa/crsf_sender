# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Standalone laptop-based drone RC control: keyboard/gamepad input drives a CRSF transmitter via an ESP32 ExpressLRS module over serial. Optional pygame stream viewer for drones with cameras. No detection, no OpenCV, no YOLO.

## Architecture

```
Main thread (display/viewer)    CRSFSender thread       GamepadPoller thread
────────────────────────────    ──────────────────       ────────────────────
startup menus                   tight loop @ module Hz   poll at 100Hz
pygame viewer OR headless       apply_held() for sticks  proportional axes
telemetry overlay               write CRSF frame         ramp throttle
                                                         button actions
```

Display and control are fully decoupled. Keyboard uses pynput; gamepad uses pygame. Stream viewer uses pygame for display + ffmpeg pipe for network streams.

## Package Structure

```
crsf_tx/
  __init__.py        — package metadata, __version__
  __main__.py        — entry point (python -m crsf_tx)
  config.py          — all user-tunable settings + key bindings + derived constants
  crsf_protocol.py   — CRSF wire protocol + telemetry frame parsers. Zero deps.
  channel_state.py   — thread-safe RC channel state + ramp accumulator
  serial_link.py     — ESP32 reset + background telemetry monitor
  control.py         — input handling, apply_held, send loop
  gamepad.py         — gamepad/joystick input via pygame
  viewer.py          — pygame stream display + ffmpeg pipe + telemetry overlay + OpenHD
  modes.py           — keyboard/gamepad/test/handshake modes + display tiers
  cli.py             — interactive startup menus
  app.py             — main() that wires everything together
```

## Running

```bash
pip install pyserial pynput pygame
python -m crsf_tx
```

## Key Configuration (crsf_tx/config.py)

| Constant | Default | Meaning |
|---|---|---|
| `ARM_CHANNEL` | `5` | Channel that must be armed (AUX1) |
| `ARM_VALUE` | `2000` | us value meaning "armed" |
| `ENABLE_VIEWER` | `True` | Master switch for pygame viewer |
| `ENABLE_TELEMETRY_OVERLAY` | `True` | Show telemetry on viewer |
| `REQUIRE_LINK_FOR_ARM` | `True` | Block arming unless link healthy |

## Display Tiers

1. Stream + telemetry overlay (video source + telemetry on)
2. Stream only (video source + telemetry off)
3. Telemetry-only window (no video + telemetry on)
4. Headless (no video + telemetry off, stdout status line)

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
- `pynput` — keyboard input (keyboard mode)
- `pygame` — gamepad input + stream viewer display
- `ffmpeg` (optional, on PATH) — network stream decoding

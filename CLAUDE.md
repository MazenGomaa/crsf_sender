# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Standalone laptop-based drone RC control: keyboard/gamepad input drives a CRSF transmitter via an ESP32 ExpressLRS module over serial. Optional ffplay video viewer for drones with cameras. No detection, no OpenCV, no YOLO.

## Architecture

```
Main thread (terminal telemetry)   CRSFSender thread       GamepadPoller thread
────────────────────────────────   ──────────────────       ────────────────────
startup menus                      tight loop @ module Hz   poll at 100Hz
terminal status line               apply_held() for sticks  proportional axes
wait for stop_event                write CRSF frame         ramp throttle
                                                            button actions

FFplay subprocess (optional)
────────────────────────────
hardware-accelerated video window
cameras via dshow/v4l2
network streams via SDP/URL
```

Display and control are fully decoupled. Keyboard uses pynput; gamepad uses pygame. Video uses ffplay (hardware-accelerated SDL2 window). Telemetry is always shown in the terminal.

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
  viewer.py          — ffplay subprocess launcher + OpenHD registration
  modes.py           — keyboard/gamepad/test/handshake modes + terminal telemetry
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
| `ENABLE_VIEWER` | `True` | Master switch for ffplay viewer |
| `REQUIRE_LINK_FOR_ARM` | `True` | Block arming unless link healthy |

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
- `pygame` — gamepad input only
- `ffmpeg` + `ffplay` (optional) — video display; run `python get_ffmpeg.py` to download, or place in project root

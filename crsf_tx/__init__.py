"""
crsf_tx — standalone CRSF/ExpressLRS RC transmitter with optional
pygame stream viewer and CRSF telemetry display.

Module map:
  crsf_protocol  — CRSF wire protocol (constants, CRC, frame build/parse). No deps.
  config         — all user-tunable settings + key bindings + derived constants.
  channel_state  — thread-safe RC channel state (+ ramp accumulator).
  serial_link    — ESP32 reset + background RADIO_ID / telemetry monitor.
  control        — input handling, apply_held, handshake, send loop.
  gamepad        — gamepad/joystick input via pygame.
  viewer         — pygame stream display + ffmpeg pipe + telemetry overlay.
  modes          — the run modes (keyboard, gamepad, test, handshake).
  cli            — interactive startup menus.
  app            — main() that wires it all together.
"""

__version__ = "6.0.0"

"""
gamepad — gamepad/joystick input via pygame.

GamepadPoller reads stick axes and button presses at GAMEPAD_POLL_HZ and writes
to ChannelState. Sticks drive CRSF channels proportionally or as a ramp
integrator. Buttons trigger the same action grammar as keyboard bindings.

All pygame interaction is contained in this file — no pygame imports leak
into any other module.
"""

import sys
import time
import threading
import traceback

from .crsf_protocol import CRSF_MIN, CRSF_MID, CRSF_MAX, us_to_crsf
from . import config


def apply_deadzone(value, deadzone):
    """Apply deadzone with rescaling to avoid a discontinuity at the edge."""
    if abs(value) < deadzone:
        return 0.0
    sign = 1.0 if value > 0 else -1.0
    return sign * (abs(value) - deadzone) / (1.0 - deadzone)


def proportional_crsf(axis_value, invert, deadzone):
    """Convert a raw axis float [-1.0, 1.0] to a CRSF channel value."""
    value = apply_deadzone(axis_value, deadzone)
    if invert:
        value = -value
    return max(CRSF_MIN, min(CRSF_MAX, CRSF_MID + int(value * config.STICK_DEFLECTION)))


def ramp_integrate(axis_value, current_float, invert, deadzone, dt):
    """Integrate a ramp axis value into the current float accumulator.
    Returns the new float value, clamped to CRSF range."""
    value = apply_deadzone(axis_value, deadzone)
    if invert:
        value = -value
    new = current_float + value * config.THROTTLE_STEP_PER_SEC * dt
    return max(float(CRSF_MIN), min(float(CRSF_MAX), new))


def apply_button_action(state, action, monitor, stop_event):
    """Apply a button action to ChannelState. Same grammar as keyboard bindings."""
    kind = action[0]
    if kind == "quit":
        stop_event.set()
        return
    if kind == "set":
        ch, val = action[1], action[2]
        is_arm_channel = (ch == config.ARM_CHANNEL)
        is_arming = is_arm_channel and (val == config.ARM_VALUE)
        if is_arming and config.REQUIRE_LINK_FOR_ARM:
            link_ok = monitor.is_link_alive(config.LINK_STALE_TIMEOUT_S)
            handshake_ok = monitor.get_status()["radio_id_count"] > 0
            if not (link_ok and handshake_ok):
                sys.stderr.write(
                    "\n[ARM BLOCKED] link not healthy "
                    f"(link_alive={link_ok}, radio_id_seen={handshake_ok}). "
                    "Arm refused.\n")
                return
        state.set_us(ch, val)
        if is_arm_channel and val != config.ARM_VALUE:
            state.set_us(3, 988)
        return
    if kind == "center":
        state.set_us(action[1], 1500)
        return
    if kind == "toggle":
        _, ch, a, b = action
        cur = state.get_crsf(ch)
        ta, tb = us_to_crsf(a), us_to_crsf(b)
        new = tb if abs(cur - ta) < abs(cur - tb) else ta
        state.set_crsf(ch, new)
        return


class GamepadPoller:
    """Polls a gamepad via pygame and writes to ChannelState."""

    def __init__(self, state, stop_event, monitor,
                 axis_map=None, button_map=None, deadzone=None):
        self._state = state
        self._stop = stop_event
        self._monitor = monitor
        self._axis_map = axis_map if axis_map is not None else config.GAMEPAD_AXIS_MAP
        self._button_map = button_map if button_map is not None else config.GAMEPAD_BUTTON_MAP
        self._deadzone = deadzone if deadzone is not None else config.GAMEPAD_DEADZONE
        self._ramp_accum = {}
        self._prev_buttons = {}
        self._thread = None

    def start(self):
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="GamepadPoller")
        self._thread.start()

    def stop(self):
        if self._thread:
            self._thread.join(timeout=2.0)

    def _run(self):
        try:
            import pygame
        except ImportError:
            sys.stderr.write(
                "\n[Gamepad] pygame not installed. Run: pip install pygame\n")
            self._stop.set()
            return

        try:
            pygame.display.init()
            pygame.joystick.init()

            if pygame.joystick.get_count() == 0:
                sys.stderr.write(
                    "\n[Gamepad] No gamepad detected. "
                    "Connect a controller and restart.\n")
                self._stop.set()
                return

            joystick = pygame.joystick.Joystick(0)
            joystick.init()
            print(f"\n[Gamepad] Connected: {joystick.get_name()}")
            print(f"  Axes: {joystick.get_numaxes()}, "
                  f"Buttons: {joystick.get_numbuttons()}")

            for axis_idx, cfg in self._axis_map.items():
                if cfg["type"] == "ramp":
                    ch = cfg["channel"]
                    self._ramp_accum[ch] = float(self._state.get_crsf(ch))

            for btn_idx in self._button_map:
                if btn_idx < joystick.get_numbuttons():
                    self._prev_buttons[btn_idx] = joystick.get_button(btn_idx)

            period = 1.0 / config.GAMEPAD_POLL_HZ
            last = time.monotonic()

            while not self._stop.is_set():
                now = time.monotonic()
                dt = now - last
                last = now
                if dt < 0.0:
                    dt = 0.0
                elif dt > config.MAX_CONTROL_DT_S:
                    dt = config.MAX_CONTROL_DT_S

                pygame.event.pump()

                for axis_idx, cfg in self._axis_map.items():
                    if axis_idx >= joystick.get_numaxes():
                        continue
                    raw = joystick.get_axis(axis_idx)
                    ch = cfg["channel"]
                    if cfg["type"] == "proportional":
                        crsf_val = proportional_crsf(
                            raw, cfg.get("invert", False), self._deadzone)
                        self._state.set_crsf(ch, crsf_val)
                    elif cfg["type"] == "ramp":
                        if ch not in self._ramp_accum:
                            self._ramp_accum[ch] = float(
                                self._state.get_crsf(ch))
                        self._ramp_accum[ch] = ramp_integrate(
                            raw, self._ramp_accum[ch],
                            cfg.get("invert", False), self._deadzone, dt)
                        self._state.set_crsf(ch, int(self._ramp_accum[ch]))

                for btn_idx, action in self._button_map.items():
                    if btn_idx >= joystick.get_numbuttons():
                        continue
                    current = joystick.get_button(btn_idx)
                    prev = self._prev_buttons.get(btn_idx, 0)
                    if current == 1 and prev == 0:
                        apply_button_action(
                            self._state, action, self._monitor, self._stop)
                    self._prev_buttons[btn_idx] = current

                elapsed = time.monotonic() - now
                sleep_time = period - elapsed
                if sleep_time > 0:
                    time.sleep(sleep_time)

        except Exception:
            traceback.print_exc()
            sys.stderr.write(
                "\n[Gamepad] Poller thread crashed. "
                "Channels frozen at last values.\n")
        finally:
            try:
                pygame.joystick.quit()
                pygame.display.quit()
            except Exception:
                pass

"""
control — flight-control logic: input handling and the CRSF send loops.

This is the layer that turns operator input (keyboard) into a steady stream
of CRSF RC frames.

Key safety properties (verified in the hardening pass):
  - dt fed to the throttle ramp is clamped (no throttle jump after a stall).
  - a stuck-stick watchdog auto-centers axes whose key-release was missed.
  - the serial send loop owns a private frame buffer (no torn frames).
  - status text goes to stdout; all errors/warnings go to stderr so the live
    status line never gets corrupted.
"""

import sys
import time
import math
import threading
import traceback

import serial

from .crsf_protocol import (
    build_rc_frame, crsf_to_us, us_to_crsf, safe_channels_state,
    CRSF_FRAME_LEN, CRSF_MIN, CRSF_MID, CRSF_MAX,
)
from . import config


# ===========================================================================
# Keyboard input
# ===========================================================================
def key_to_name(key):
    """Normalize a pynput key event into a lowercase name string, or None."""
    char = getattr(key, "char", None)
    if char:
        return char.lower()
    name = getattr(key, "name", None)
    if name:
        return name.lower()
    return None


def make_key_handlers(state, stop_event, bindings, monitor):
    """Build (on_press, on_release) callbacks for a pynput keyboard listener.
    Handlers translate key events into ChannelState mutations per `bindings`."""

    def safe(fn):
        # Never let an exception in a key handler kill the listener thread.
        def wrap(key):
            try:
                return fn(key)
            except Exception:
                traceback.print_exc()
        return wrap

    @safe
    def on_press(key):
        name = key_to_name(key)
        if name is None or name not in bindings:
            return
        action = bindings[name]
        kind = action[0]
        if kind == "quit":
            stop_event.set()
            return False  # stops the listener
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
        if kind in ("axis_hold", "axis_ramp", "axis_ramp_center"):
            state.add_held(name, action)

    @safe
    def on_release(key):
        name = key_to_name(key)
        if name is None:
            return
        action = bindings.get(name)
        if action and action[0] in ("axis_hold", "axis_ramp", "axis_ramp_center"):
            state.remove_held(name)

    return on_press, on_release


def apply_held(state, dt, ramp_per_sec):
    """Apply currently-held keys to the channel state for one control tick.

    This function has four phases (kept together because they share the
    held-key scan and splitting them adds risk in flight code):

      PHASE 1 — dt clamp (SAFETY): bound dt so a stalled loop can't translate a
                large time gap into a huge throttle jump in one tick.
      PHASE 2 — stuck-stick watchdog (SAFETY): force-release any axis held longer
                than MAX_HOLD_S (a lost key-release would otherwise strand it).
      PHASE 3 — apply held axes: deflect axis_hold channels, ramp axis_ramp
                channels, ramp axis_ramp_center channels, and auto-center any
                axis_hold channel not currently held.
      PHASE 4 — ramp released axis_ramp_center channels back to center.
    """
    # PHASE 1 — clamp dt
    if dt < 0.0:
        dt = 0.0
    elif dt > config.MAX_CONTROL_DT_S:
        dt = config.MAX_CONTROL_DT_S

    now = time.monotonic()
    held = state.held_actions()          # list of (action, t_pressed)
    held_axis_channels = set()
    held_ramp_center_channels = set()

    for action, t_pressed in held:
        # PHASE 2 — watchdog
        if now - t_pressed > config.MAX_HOLD_S:
            state.drop_held_by_action(action)
            continue

        # PHASE 3 — apply
        kind = action[0]
        if kind == "axis_hold":
            ch, target_us = action[1], action[2]
            crsf_val = us_to_crsf(target_us)
            crsf_val = max(CRSF_MID - config.STICK_DEFLECTION,
                           min(CRSF_MID + config.STICK_DEFLECTION, crsf_val))
            state.set_crsf(ch, crsf_val)
            held_axis_channels.add(ch)
        elif kind == "axis_ramp":
            ch, target_us = action[1], action[2]
            target_crsf = us_to_crsf(target_us)
            cur = state.get_crsf(ch)
            step = state.ramp_step(ch, ramp_per_sec * dt)   # D1: accumulator lives in state
            if target_crsf > cur:
                state.set_crsf(ch, min(target_crsf, cur + step))
            elif target_crsf < cur:
                state.set_crsf(ch, max(target_crsf, cur - step))
        elif kind == "axis_ramp_center":
            ch, target_us = action[1], action[2]
            target_crsf = us_to_crsf(target_us)
            target_crsf = max(CRSF_MID - config.STICK_DEFLECTION,
                               min(CRSF_MID + config.STICK_DEFLECTION, target_crsf))
            cur = state.get_crsf(ch)
            step = state.ramp_step(ch, config.STICK_RAMP_UP_PER_SEC * dt)
            if target_crsf > cur:
                state.set_crsf(ch, min(target_crsf, cur + step))
            elif target_crsf < cur:
                state.set_crsf(ch, max(target_crsf, cur - step))
            held_ramp_center_channels.add(ch)

    # Auto-center any axis_hold channel whose key isn't currently held.
    for ch in config.ALL_AXIS_HOLD_CHANNELS - held_axis_channels:
        state.set_us(ch, 1500)

    # PHASE 4 — ramp released axis_ramp_center channels back to center.
    for ch in config.ALL_AXIS_RAMP_CENTER_CHANNELS - held_ramp_center_channels:
        cur = state.get_crsf(ch)
        if cur != CRSF_MID:
            step = state.ramp_step(ch, config.STICK_RAMP_DOWN_PER_SEC * dt)
            if step < 1:
                step = 1
            if cur > CRSF_MID:
                state.set_crsf(ch, max(CRSF_MID, cur - step))
            else:
                state.set_crsf(ch, min(CRSF_MID, cur + step))


def apply_test_sweep(state, t):
    """Drive a few channels in a deterministic sweep for hands-free testing."""
    state.set_crsf(1, int(CRSF_MID + (CRSF_MAX - CRSF_MID) * 0.9 *
                          math.sin(t * 2 * math.pi * 0.5)))
    state.set_crsf(5, CRSF_MAX if int(t / 2) % 2 else CRSF_MIN)
    phase = (t % 10.0) / 10.0
    if phase < 0.5:
        state.set_crsf(3, int(CRSF_MIN + (CRSF_MAX - CRSF_MIN) * phase * 2))
    else:
        state.set_crsf(3, int(CRSF_MAX - (CRSF_MAX - CRSF_MIN) * (phase - 0.5) * 2))


# ===========================================================================
# Connect + handshake
# ===========================================================================
def do_handshake(ser, monitor):
    """Stream safe-channels at HANDSHAKE_RATE_HZ and watch for a RADIO_ID reply.
    Returns the module's requested rate (Hz) if it sends one, else None."""
    print(f"\nHandshake: streaming safe channels @ {config.HANDSHAKE_RATE_HZ} Hz, "
          f"listening for RADIO_ID (timeout {config.HANDSHAKE_TIMEOUT_S:.0f} s)...")
    frame = build_rc_frame(safe_channels_state())
    period = 1.0 / config.HANDSHAKE_RATE_HZ
    deadline = time.monotonic() + config.HANDSHAKE_TIMEOUT_S
    last_send = 0.0
    sent = 0
    while time.monotonic() < deadline:
        now = time.monotonic()
        if now - last_send >= period:
            try:
                ser.write(frame)
                sent += 1
            except serial.SerialException as e:
                sys.stderr.write(f"\n  Write error during handshake: {e}\n")
                return None
            last_send = now
        status = monitor.get_status()
        if status["last_radio_id"]:
            info = status["last_radio_id"]
            print(f"  >> RADIO_ID received: rate = {info['rate_hz']:.1f} Hz, "
                  f"period = {info['period_us']:.1f} us, offset = {info['offset_us']:.1f} us")
            print(f"  ({sent} handshake frames sent, "
                  f"{status['frames_rx']} CRSF frames received from module)")
            return info["rate_hz"]
        time.sleep(0.01)

    status = monitor.get_status()
    print(f"  No RADIO_ID received after {config.HANDSHAKE_TIMEOUT_S:.0f} s.")
    print(f"  ({sent} handshake frames sent, "
          f"{status['frames_rx']} CRSF frames received from module)")
    if status["frames_rx"] == 0:
        print("  Module is silent. Check: antenna attached, baud correct, "
              "wiring, and that this is actually the ELRS TX's port.")
    return None


# ===========================================================================
# The CRSF send loop (runs on its own thread in keyboard mode)
# ===========================================================================
def run_crsf_sender(ser, state, rate_hz, ramp_per_sec, monitor, stop_event, skip_held=False):
    """Dedicated CRSF serial thread. Owns a private frame buffer so frames can
    never be torn."""
    period = 1.0 / rate_hz
    t_start = time.monotonic()
    last = t_start
    next_send = t_start
    next_status = t_start + 0.25
    sent = 0
    errs = 0
    frame_buf = bytearray(CRSF_FRAME_LEN)   # this thread's private buffer

    while not stop_event.is_set():
        now = time.monotonic()
        dt = now - last
        last = now

        if not skip_held:
            apply_held(state, dt, ramp_per_sec)

        snap = state.snapshot()
        try:
            ser.write(build_rc_frame(snap, frame_buf))
            sent += 1
        except serial.SerialException as e:
            # Don't sleep on a transient hiccup — that would turn one dropped
            # frame into a multi-frame control hole. Count it; ELRS repeats the
            # last good frame meanwhile. Throttle the print so a persistent fault
            # doesn't flood stderr and steal loop time.
            errs += 1
            if errs <= 5 or errs % 250 == 0:
                sys.stderr.write(f"\n[CRSF] serial write error #{errs}: {e}\n")

        if now >= next_status:
            next_status = now + 0.25
            _print_status(state, snap, monitor, sent, errs, now - t_start)

        # Pace the loop to the target rate, resyncing if we fell badly behind.
        next_send += period
        slack = next_send - time.monotonic()
        if slack > 0:
            time.sleep(slack)
        elif slack < -period:
            next_send = time.monotonic()


def _print_status(state, snap, monitor, sent, errs, elapsed):
    """Render the single-line live status to stdout (errors go to stderr)."""
    rate_meas = sent / max(elapsed, 0.001)
    vals = [crsf_to_us(snap[i]) for i in range(8)]
    mon_rid = monitor.get_status()["radio_id_count"]
    link_str = "LINK:ok   " if monitor.is_link_alive(config.LINK_STALE_TIMEOUT_S) else "LINK:STALE"
    det_str = ""
    sys.stdout.write(
        f"\rR:{vals[0]:4d} P:{vals[1]:4d} T:{vals[2]:4d} Y:{vals[3]:4d}  "
        f"A1:{vals[4]:4d} A2:{vals[5]:4d} A3:{vals[6]:4d} A4:{vals[7]:4d}  "
        f"{det_str}{link_str} tx={sent}({rate_meas:.0f}/s) err={errs} sync={mon_rid}   ")
    sys.stdout.flush()


def send_safe_shutdown(ser, count=10, interval=0.02):
    """Send disarm + throttle-low frames before closing the port. Uses a fresh
    buffer (build_rc_frame default) so it never shares state with the send loop."""
    frame = build_rc_frame(safe_channels_state())
    for _ in range(count):
        try:
            ser.write(frame)
            time.sleep(interval)
        except Exception:
            break

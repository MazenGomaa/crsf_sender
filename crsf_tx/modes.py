"""
modes — the run modes.

  - run_keyboard:       keyboard control + optional viewer
  - run_gamepad:        gamepad control + optional viewer
  - run_test:           hands-free auto-sweep
  - run_handshake_only: stay in safe-channels forever
"""

import sys
import time
import threading

import serial

from . import config
from .crsf_protocol import build_rc_frame, crsf_to_us
from .channel_state import ChannelState
from .control import (
    make_key_handlers, apply_test_sweep, run_crsf_sender,
)

try:
    from pynput import keyboard
    HAVE_PYNPUT = True
except ImportError:
    HAVE_PYNPUT = False


def _headless_loop(state, monitor, stop_event):
    """Tier 4: no window, periodic stdout status line."""
    period = 0.25
    next_print = time.monotonic()
    try:
        while not stop_event.is_set():
            now = time.monotonic()
            if now >= next_print:
                next_print = now + period
                snap = state.snapshot()
                vals = [crsf_to_us(snap[i]) for i in range(8)]
                armed = (state.get_crsf(config.ARM_CHANNEL) == config.ARM_CRSF)
                arm_tag = "ARM" if armed else "DIS"
                link_tag = "LINK:ok" if monitor.is_link_alive(config.LINK_STALE_TIMEOUT_S) else "LINK:STALE"
                sys.stdout.write(
                    f"\rR:{vals[0]:4d} P:{vals[1]:4d} T:{vals[2]:4d} Y:{vals[3]:4d}  "
                    f"A1:{vals[4]:4d} A2:{vals[5]:4d} A3:{vals[6]:4d} A4:{vals[7]:4d}  "
                    f"{arm_tag}  {link_tag}   ")
                sys.stdout.flush()
            stop_event.wait(0.01)
    except KeyboardInterrupt:
        stop_event.set()


def _teardown(stop_event, input_handler, crsf_thread, viewer):
    """Shared cleanup for keyboard and gamepad modes."""
    stop_event.set()
    if input_handler is not None:
        try:
            if hasattr(input_handler, "stop"):
                input_handler.stop()
        except Exception:
            pass
    if crsf_thread is not None:
        crsf_thread.join(timeout=2.0)
        if crsf_thread.is_alive():
            sys.stderr.write("\n[CRSF] WARNING: control thread did not stop cleanly.\n")
    if viewer is not None:
        viewer.stop()


def run_keyboard(ser, state, rate_hz, ramp_per_sec, monitor,
                 viewer_source=None, telemetry_on=True):
    """Keyboard control with optional stream viewer."""
    if not HAVE_PYNPUT:
        sys.exit("pynput not installed. Run: pip install pynput")

    print(f"\nKeyboard mode @ {rate_hz:.0f} Hz. Press Esc to quit.\n")
    from .cli import print_keymap_compact
    print_keymap_compact()

    stop_event = threading.Event()
    on_press, on_release = make_key_handlers(state, stop_event, config.KEY_BINDINGS, monitor)
    listener = keyboard.Listener(on_press=on_press, on_release=on_release)
    listener.start()

    crsf_thread = threading.Thread(
        target=run_crsf_sender,
        args=(ser, state, rate_hz, ramp_per_sec, monitor, stop_event),
        daemon=True, name="CRSFSender",
    )
    crsf_thread.start()

    viewer = None
    try:
        if viewer_source is not None or telemetry_on:
            from .viewer import StreamViewer
            viewer = StreamViewer(state, monitor, stop_event,
                                  source=viewer_source, telemetry_on=telemetry_on)
            viewer.start()
            viewer.run_display()
        else:
            _headless_loop(state, monitor, stop_event)
    finally:
        _teardown(stop_event, listener, crsf_thread, viewer)


def run_gamepad(ser, state, rate_hz, ramp_per_sec, monitor,
                viewer_source=None, telemetry_on=True):
    """Gamepad control with optional stream viewer."""
    try:
        import pygame
    except ImportError:
        sys.exit("pygame not installed. Run: pip install pygame")

    from .gamepad import GamepadPoller

    print(f"\nGamepad mode @ {rate_hz:.0f} Hz. PS button to quit.\n")

    stop_event = threading.Event()
    poller = GamepadPoller(state, stop_event, monitor)
    poller.start()

    crsf_thread = threading.Thread(
        target=run_crsf_sender,
        args=(ser, state, rate_hz, ramp_per_sec, monitor, stop_event),
        kwargs={"skip_held": True},
        daemon=True, name="CRSFSender",
    )
    crsf_thread.start()

    viewer = None
    try:
        if viewer_source is not None or telemetry_on:
            from .viewer import StreamViewer
            viewer = StreamViewer(state, monitor, stop_event,
                                  source=viewer_source, telemetry_on=telemetry_on)
            viewer.start()
            viewer.run_display()
        else:
            _headless_loop(state, monitor, stop_event)
    finally:
        _teardown(stop_event, poller, crsf_thread, viewer)


def run_test(ser, state, rate_hz, monitor):
    """Hands-free auto-sweep: roll oscillates, throttle ramps, AUX1 toggles."""
    print(f"\nAuto-sweep test mode @ {rate_hz:.0f} Hz. Ctrl+C to quit.\n"
          "Roll oscillates, throttle ramps, AUX1 toggles.\n")
    period = 1.0 / rate_hz
    t_start = time.monotonic()
    next_send = t_start
    next_status = t_start + 0.25
    sent = 0
    errs = 0
    try:
        while True:
            now = time.monotonic()
            apply_test_sweep(state, now - t_start)
            snap = state.snapshot()
            try:
                ser.write(build_rc_frame(snap))
                sent += 1
            except serial.SerialException as e:
                errs += 1
                sys.stderr.write(f"\nSerial write error: {e}\n")
                time.sleep(0.2)
            if now >= next_status:
                next_status = now + 0.25
                rate_meas = sent / max(now - t_start, 0.001)
                vals = [crsf_to_us(snap[i]) for i in range(8)]
                mon_rid = monitor.get_status()["radio_id_count"]
                sys.stdout.write(
                    f"\rR:{vals[0]:4d} P:{vals[1]:4d} T:{vals[2]:4d} Y:{vals[3]:4d}  "
                    f"A1:{vals[4]:4d} A2:{vals[5]:4d}  "
                    f"tx={sent}({rate_meas:.0f}/s) err={errs} sync={mon_rid}   ")
                sys.stdout.flush()
            next_send += period
            slack = next_send - time.monotonic()
            if slack > 0:
                time.sleep(slack)
            elif slack < -period:
                next_send = time.monotonic()
    except KeyboardInterrupt:
        pass


def run_handshake_only(ser, monitor):
    """Stay in safe-channels mode forever (useful for binding / link debug)."""
    from .crsf_protocol import safe_channels_state
    print(f"\nHandshake-only mode @ {config.HANDSHAKE_RATE_HZ} Hz. Ctrl+C to quit.")
    print("Sending safe channels (sticks centered, AUX1 LOW, throttle MIN).\n")
    frame = build_rc_frame(safe_channels_state())
    period = 1.0 / config.HANDSHAKE_RATE_HZ
    t_start = time.monotonic()
    next_send = t_start
    next_status = t_start + 0.5
    sent = 0
    try:
        while True:
            ser.write(frame)
            sent += 1
            now = time.monotonic()
            if now >= next_status:
                next_status = now + 0.5
                st = monitor.get_status()
                sys.stdout.write(
                    f"\rsent={sent} ({config.HANDSHAKE_RATE_HZ}/s)  "
                    f"rx_frames={st['frames_rx']}  radio_id_count={st['radio_id_count']}   ")
                sys.stdout.flush()
            next_send += period
            slack = next_send - time.monotonic()
            if slack > 0:
                time.sleep(slack)
            elif slack < -period:
                next_send = time.monotonic()
    except KeyboardInterrupt:
        pass

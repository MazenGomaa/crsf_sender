"""
app — the entrypoint that wires the pieces together.

Two front ends share one core: main_gui() opens the PySide6 window (the
default), main() runs the command-line version (`--cli`).

Command-line flow: pick port/baud -> open+reset -> start link monitor -> handshake to learn
the rate -> pick mode -> run the chosen mode -> on exit, send safe-shutdown
frames and clean up.
"""

import sys

import serial

from . import config
from . import cli
from .channel_state import ChannelState
from .serial_link import open_and_reset_esp32, LinkMonitor
from .control import do_handshake, send_safe_shutdown
from .modes import run_keyboard, run_test, run_handshake_only, run_gamepad


def main():
    """Command-line entrypoint: terminal menus and telemetry, no Qt needed."""
    load_user_config()
    cli.banner()

    _winmm = None
    if sys.platform == "win32":
        try:
            import ctypes
            _winmm = ctypes.windll.winmm
            _winmm.timeBeginPeriod(1)
        except Exception:
            pass

    port = cli.select_port()
    baud = cli.select_baud()

    print(f"\nConnecting to {port} @ {baud} baud...")
    if config.ENABLE_ESP32_RESET:
        print(f"Resetting ESP32 (DTR/RTS pulse, {config.RESET_PULSE_MS} ms reset, "
              f"{config.BOOT_WAIT_S:.1f} s boot wait)...")
    else:
        print("ESP32 reset disabled; bringing link up via RC-stream handshake.")
    try:
        ser = open_and_reset_esp32(port, baud)
    except serial.SerialException as e:
        sys.exit(f"\nCould not open {port}: {e}")
    print("  Port open.")

    monitor = LinkMonitor(ser)
    monitor.start()

    negotiated_rate = do_handshake(ser, monitor)
    run_rate = negotiated_rate if negotiated_rate else config.DEFAULT_RUN_RATE_HZ
    if negotiated_rate:
        print(f"\nUsing module-requested rate: {run_rate:.0f} Hz")
    else:
        print(f"\nUsing fallback rate: {run_rate:.0f} Hz "
              f"(module didn't send RADIO_ID; this is fine for many setups)")

    mode = cli.select_mode()
    state = ChannelState()

    input_mode = "keyboard"
    viewer_source = None

    if mode == "keyboard":
        input_mode = cli.select_input_mode()
        if config.ENABLE_VIEWER:
            viewer_source = cli.select_viewer_source()
        if viewer_source is not None:
            res_w, res_h = cli.select_resolution()
            config.STREAM_DISPLAY_WIDTH = res_w
            config.STREAM_DISPLAY_HEIGHT = res_h

    try:
        if mode == "keyboard" and input_mode == "gamepad":
            run_gamepad(ser, state, run_rate, config.THROTTLE_STEP_PER_SEC,
                        monitor, viewer_source)
        elif mode == "keyboard":
            run_keyboard(ser, state, run_rate, config.THROTTLE_STEP_PER_SEC,
                         monitor, viewer_source)
        elif mode == "test":
            run_test(ser, state, run_rate, monitor)
        elif mode == "handshake":
            run_handshake_only(ser, monitor)
    finally:
        monitor.stop()
        print("\nSending safe shutdown frames...")
        send_safe_shutdown(ser)
        try:
            ser.close()
        except Exception:
            pass
        if _winmm is not None:
            try:
                _winmm.timeEndPeriod(1)
            except Exception:
                pass
        print("\nStopped.")


def load_user_config():
    """Apply settings.json and the active keyboard/gamepad templates to config.

    Shared by the GUI and the command-line version so both fly with the same
    settings and bindings. Qt-free. Returns the loaded settings dict.
    """
    from . import settings
    from .gui import templates

    data = settings.load()
    settings.apply(data)
    kb_name = data.get("active_keyboard_template")
    if kb_name and kb_name != templates.BUILTIN:
        kb = templates.load_template(templates.KEYBOARD, kb_name)
        if kb:
            templates.apply_keyboard(kb)
    gp_name = data.get("active_gamepad_template")
    if gp_name and gp_name != templates.BUILTIN:
        gp = templates.load_template(templates.GAMEPAD, gp_name)
        if gp:
            templates.apply_gamepad(gp)
    return data


def main_gui():
    """GUI entrypoint: settings + templates, then the window."""
    _winmm = None
    if sys.platform == "win32":
        try:
            import ctypes
            _winmm = ctypes.windll.winmm
            _winmm.timeBeginPeriod(1)   # 1 ms timer resolution for sender pacing
        except Exception:
            pass

    from PySide6.QtWidgets import QApplication
    from .gui.main_window import MainWindow

    data = load_user_config()

    app = QApplication(sys.argv)
    window = MainWindow(data)
    window.show()
    rc = app.exec()

    if _winmm is not None:
        try:
            _winmm.timeEndPeriod(1)
        except Exception:
            pass
    sys.exit(rc)

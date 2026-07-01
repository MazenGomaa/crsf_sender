"""
cli — interactive startup menus (serial port, baud, mode, viewer source).

Pure UI: prompts the operator and returns their choices. No control logic here.
"""

import sys

import serial
import serial.tools.list_ports

from . import config
from .viewer import parse_stream_port


def banner():
    print("=" * 60)
    print("  CRSF transmitter — crsf_sender (v6)")
    print("=" * 60)


def select_port():
    print("\nScanning serial ports...")
    ports = list(serial.tools.list_ports.comports())
    if not ports:
        sys.exit("No serial ports found. Is the TX module plugged in?")
    print()
    for i, p in enumerate(ports):
        print(f"  [{i}] {p.device:20s} {p.description}")
    while True:
        try:
            raw = input("\nSelect port [0]: ").strip()
        except (EOFError, KeyboardInterrupt):
            sys.exit("\nCancelled.")
        raw = raw or "0"
        try:
            idx = int(raw)
            if 0 <= idx < len(ports):
                return ports[idx].device
        except ValueError:
            pass
        print("  Invalid choice.")


def select_baud():
    print("\nBaud rate:")
    default_idx = config.BAUD_OPTIONS.index(config.DEFAULT_BAUD) \
        if config.DEFAULT_BAUD in config.BAUD_OPTIONS else 0
    for i, b in enumerate(config.BAUD_OPTIONS):
        marker = "  (default)" if i == default_idx else ""
        print(f"  [{i}] {b}{marker}")
    print("  [c] custom...")
    while True:
        try:
            raw = input(f"\nSelect baud [{default_idx}]: ").strip()
        except (EOFError, KeyboardInterrupt):
            sys.exit("\nCancelled.")
        if not raw:
            return config.BAUD_OPTIONS[default_idx]
        if raw.lower() == "c":
            try:
                return int(input("  Enter baud rate: ").strip())
            except (ValueError, EOFError, KeyboardInterrupt):
                print("  Invalid number.")
                continue
        try:
            idx = int(raw)
            if 0 <= idx < len(config.BAUD_OPTIONS):
                return config.BAUD_OPTIONS[idx]
        except ValueError:
            pass
        try:
            return int(raw)
        except ValueError:
            pass
        print("  Invalid choice.")


def select_mode():
    modes = [
        ("keyboard",  "Keyboard control"),
        ("test",      "Auto-sweep test (no keys needed)"),
        ("handshake", "Handshake only (keep sending safe channels)"),
    ]
    print("\nMode:")
    for i, (k, desc) in enumerate(modes):
        marker = "  (default)" if i == 0 else ""
        print(f"  [{i}] {desc}{marker}")
    while True:
        try:
            raw = input("\nSelect mode [0]: ").strip()
        except (EOFError, KeyboardInterrupt):
            sys.exit("\nCancelled.")
        if not raw:
            return modes[0][0]
        try:
            idx = int(raw)
            if 0 <= idx < len(modes):
                return modes[idx][0]
        except ValueError:
            pass
        print("  Invalid choice.")


def select_input_mode():
    """Select keyboard or gamepad input."""
    print("\nInput mode:")
    print("  [1] Keyboard")
    print("  [2] Gamepad")
    while True:
        try:
            raw = input("\nSelect input mode [1]: ").strip()
        except (EOFError, KeyboardInterrupt):
            sys.exit("\nCancelled.")
        if not raw or raw == "1":
            return "keyboard"
        if raw == "2":
            return "gamepad"
        print("  Invalid choice.")


def _trigger_firewall_prompt(port):
    """Briefly bind a UDP socket so Windows shows its firewall allow/block dialog."""
    if sys.platform != "win32":
        return
    import socket
    s = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("0.0.0.0", port))
        print(f"  Firewall: UDP port {port} is accessible.")
    except OSError:
        print(f"  WARNING: could not bind UDP port {port} — stream may be blocked.")
        print("  If Windows showed a firewall dialog, click Allow and restart.")
    finally:
        if s:
            try:
                s.close()
            except Exception:
                pass


def select_viewer_source():
    """Return None (control-only), int (camera index), or str (stream URL)."""
    print("\nViewer source:")
    print("  [0] None (control only)")
    print("  [1] USB webcam            (index 0)")
    print("  [2] USB capture card      (index 1)")
    print("  [3] WiFi  - OpenHD UDP    (auto-registers)")
    print("  [4] Ethernet - IP camera  (rtsp:// or http://)")
    print("  [5] Generic UDP stream    (plain udp://, NOT OpenHD)")
    print("  [c] Custom index or URL...")
    while True:
        try:
            raw = input("\nSelect viewer source [0]: ").strip()
        except (EOFError, KeyboardInterrupt):
            sys.exit("\nCancelled.")
        if not raw or raw == "0":
            return None

        if raw == "1":
            return 0
        if raw == "2":
            return 1

        if raw == "3":
            url = config.STREAM_URL
            try:
                custom = input(f"  OpenHD UDP URL [{config.STREAM_URL}]: ").strip()
                if custom:
                    url = custom
            except (EOFError, KeyboardInterrupt):
                sys.exit("\nCancelled.")
            _trigger_firewall_prompt(parse_stream_port(url))
            return url

        if raw == "4":
            try:
                url = input("  IP camera URL (rtsp://... or http://...): ").strip()
            except (EOFError, KeyboardInterrupt):
                sys.exit("\nCancelled.")
            if not url:
                print("  No URL entered.")
                continue
            config.OPENHD_ENABLED = False
            return url

        if raw == "5":
            try:
                url = input("  UDP URL [udp://@0.0.0.0:5600]: ").strip() or "udp://@0.0.0.0:5600"
            except (EOFError, KeyboardInterrupt):
                sys.exit("\nCancelled.")
            config.OPENHD_ENABLED = False
            _trigger_firewall_prompt(parse_stream_port(url))
            return url

        if raw.lower() == "c":
            try:
                custom = input("  Enter device index or stream URL: ").strip()
                if "://" in custom:
                    if custom.lower().startswith("udp://"):
                        _trigger_firewall_prompt(parse_stream_port(custom))
                    return custom
                return int(custom)
            except (ValueError, EOFError, KeyboardInterrupt):
                print("  Invalid input.")
                continue

        print("  Invalid choice.")


def select_telemetry(has_viewer):
    """Ask whether to show telemetry. Returns True/False."""
    if has_viewer:
        prompt = "\nTelemetry overlay? [Y/n]: "
    else:
        prompt = "\nTelemetry window? [Y/n]: "
    try:
        raw = input(prompt).strip().lower()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nCancelled.")
    return raw != "n"


def print_keymap_compact():
    print("Key bindings:")
    for key, action in config.KEY_BINDINGS.items():
        kind = action[0]
        if kind == "quit":
            print(f"  {key:<8s}  quit")
        elif kind == "set":
            print(f"  {key:<8s}  CH{action[1]}  set {action[2]}us")
        elif kind == "toggle":
            print(f"  {key:<8s}  CH{action[1]}  toggle {action[2]}/{action[3]}us")
        elif kind == "center":
            print(f"  {key:<8s}  CH{action[1]}  center 1500us")
        elif kind == "axis_hold":
            print(f"  {key:<8s}  CH{action[1]}  hold -> {action[2]}us")
        elif kind == "axis_ramp":
            print(f"  {key:<8s}  CH{action[1]}  ramp -> {action[2]}us")
        elif kind == "axis_ramp_center":
            print(f"  {key:<8s}  CH{action[1]}  ramp -> {action[2]}us (smooth)")

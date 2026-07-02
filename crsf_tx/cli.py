"""
cli — interactive startup menus (serial port, baud, mode, viewer source).

Pure UI: prompts the operator and returns their choices. No control logic here.
"""

import sys

import serial
import serial.tools.list_ports

from . import config
from .viewer import parse_stream_port, scan_cameras, find_ffmpeg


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


def _select_usb_camera():
    """Scan USB cameras via ffmpeg and let the user pick one. Returns 'cam:DeviceName' or None."""
    if not find_ffmpeg():
        print("  ERROR: ffmpeg not found. Run: python get_ffmpeg.py")
        return None
    print("\n  Scanning USB video devices...")
    cameras = scan_cameras()
    if not cameras:
        print("  No USB cameras detected.")
        return None
    print()
    for i, cam in enumerate(cameras):
        print(f"    [{i}] {cam}")
    while True:
        try:
            raw = input(f"\n  Select camera [0]: ").strip()
        except (EOFError, KeyboardInterrupt):
            sys.exit("\nCancelled.")
        if not raw:
            return f"cam:{cameras[0]}"
        try:
            idx = int(raw)
            if 0 <= idx < len(cameras):
                return f"cam:{cameras[idx]}"
        except ValueError:
            pass
        print("    Invalid choice.")


def select_resolution():
    """Ask user for video resolution. Returns (width, height)."""
    options = [
        (320, 240),
        (640, 480),
        (800, 600),
        (1280, 720),
        (1920, 1080),
    ]
    default_idx = 1
    print("\nDisplay resolution:")
    for i, (w, h) in enumerate(options):
        marker = "  (default)" if i == default_idx else ""
        print(f"  [{i}] {w}x{h}{marker}")
    print("  [c] custom...")
    while True:
        try:
            raw = input(f"\nSelect resolution [{default_idx}]: ").strip()
        except (EOFError, KeyboardInterrupt):
            sys.exit("\nCancelled.")
        if not raw:
            return options[default_idx]
        if raw.lower() == "c":
            try:
                custom = input("  Enter WxH (e.g. 1024x768): ").strip()
                w, h = custom.lower().split("x")
                return (int(w), int(h))
            except (ValueError, EOFError, KeyboardInterrupt):
                print("  Invalid format. Use WxH (e.g. 1024x768).")
                continue
        try:
            idx = int(raw)
            if 0 <= idx < len(options):
                return options[idx]
        except ValueError:
            pass
        print("  Invalid choice.")


def select_viewer_source():
    """Return None (control-only) or str ('cam:Name' or stream URL)."""
    print("\nViewer source:")
    print("  [0] None (control only)")
    print("  [1] USB camera")
    print("  [2] WiFi  - OpenHD UDP    (auto-registers)")
    print("  [3] Ethernet - IP camera  (rtsp:// or http://)")
    print("  [4] Generic UDP stream    (plain udp://, NOT OpenHD)")
    print("  [c] Custom URL...")
    while True:
        try:
            raw = input("\nSelect viewer source [0]: ").strip()
        except (EOFError, KeyboardInterrupt):
            sys.exit("\nCancelled.")
        if not raw or raw == "0":
            return None

        if raw == "1":
            idx = _select_usb_camera()
            if idx is None:
                continue
            return idx

        if raw == "2":
            url = config.STREAM_URL
            try:
                custom = input(f"  OpenHD UDP URL [{config.STREAM_URL}]: ").strip()
                if custom:
                    url = custom
            except (EOFError, KeyboardInterrupt):
                sys.exit("\nCancelled.")
            _trigger_firewall_prompt(parse_stream_port(url))
            return url

        if raw == "3":
            try:
                url = input("  IP camera URL (rtsp://... or http://...): ").strip()
            except (EOFError, KeyboardInterrupt):
                sys.exit("\nCancelled.")
            if not url:
                print("  No URL entered.")
                continue
            config.OPENHD_ENABLED = False
            return url

        if raw == "4":
            try:
                url = input("  UDP URL [udp://@0.0.0.0:5600]: ").strip() or "udp://@0.0.0.0:5600"
            except (EOFError, KeyboardInterrupt):
                sys.exit("\nCancelled.")
            config.OPENHD_ENABLED = False
            _trigger_firewall_prompt(parse_stream_port(url))
            return url

        if raw.lower() == "c":
            try:
                custom = input("  Enter stream URL: ").strip()
                if not custom:
                    print("  No URL entered.")
                    continue
                if custom.lower().startswith("udp://"):
                    _trigger_firewall_prompt(parse_stream_port(custom))
                return custom
            except (EOFError, KeyboardInterrupt):
                print("  Cancelled.")
                continue

        print("  Invalid choice.")


_CHANNEL_LABELS = {
    1: "Roll", 2: "Pitch", 3: "Throttle", 4: "Yaw",
    5: "Arm (AUX1)", 6: "AUX2", 7: "AUX3", 8: "AUX4",
    9: "AUX5", 10: "AUX6", 11: "AUX7", 12: "AUX8",
    13: "AUX9", 14: "AUX10", 15: "AUX11", 16: "AUX12",
}

_KEY_DISPLAY = {
    "left": "←", "right": "→", "up": "↑", "down": "↓",
    "esc": "Esc", "space": "Space", "tab": "Tab",
    "shift": "Shift", "ctrl": "Ctrl", "alt": "Alt",
}

_US_LABELS = {1000: "low", 1500: "mid", 2000: "high", 988: "min", 2012: "max"}


def print_keymap_compact():
    print("Key bindings:")
    for key, action in config.KEY_BINDINGS.items():
        kind = action[0]
        disp = _KEY_DISPLAY.get(key, key.upper() if len(key) == 1 else key)
        if kind == "quit":
            print(f"  {disp:<8s}  Quit")
        elif kind == "set":
            ch = action[1]
            label = _CHANNEL_LABELS.get(ch, f"CH{ch}")
            val = _US_LABELS.get(action[2], f"{action[2]}us")
            print(f"  {disp:<8s}  {label} = {val}")
        elif kind == "toggle":
            ch = action[1]
            label = _CHANNEL_LABELS.get(ch, f"CH{ch}")
            a = _US_LABELS.get(action[2], f"{action[2]}us")
            b = _US_LABELS.get(action[3], f"{action[3]}us")
            print(f"  {disp:<8s}  {label} toggle {a}/{b}")
        elif kind == "center":
            ch = action[1]
            label = _CHANNEL_LABELS.get(ch, f"CH{ch}")
            print(f"  {disp:<8s}  {label} center")
        elif kind in ("axis_hold", "axis_ramp"):
            ch = action[1]
            label = _CHANNEL_LABELS.get(ch, f"CH{ch}")
            direction = "↑" if action[2] >= 1500 else "↓"
            print(f"  {disp:<8s}  {label} {direction}")
        elif kind == "axis_ramp_center":
            ch = action[1]
            label = _CHANNEL_LABELS.get(ch, f"CH{ch}")
            direction = "↑" if action[2] >= 1500 else "↓"
            print(f"  {disp:<8s}  {label} {direction}")

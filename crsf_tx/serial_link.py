"""
serial_link — serial port setup and the background read monitor.

Two responsibilities:
  - open_and_reset_esp32(): open the port and optionally pulse DTR/RTS to reboot
    the ESP32 into normal firmware (best-effort; never fatal).
  - LinkMonitor: a background thread that parses everything the module sends and
    tracks the latest RADIO_ID so the control loop can adopt the module's rate.
"""

import sys
import time
import threading

import serial

from .crsf_protocol import (
    CRSFParser, parse_radio_id, CRSF_FRAMETYPE_RADIO_ID,
    CRSF_FRAMETYPE_LINK_STATISTICS, CRSF_FRAMETYPE_BATTERY,
    CRSF_FRAMETYPE_GPS, CRSF_FRAMETYPE_ATTITUDE, CRSF_FRAMETYPE_FLIGHT_MODE,
    parse_link_statistics, parse_battery, parse_gps, parse_attitude,
    parse_flight_mode, TelemetryData,
)
from . import config


def open_and_reset_esp32(port, baud):
    """Open the serial port and, if enabled, pulse DTR/RTS to reboot the ESP32
    into normal firmware (not bootloader): DTR stays de-asserted (GPIO0 HIGH)
    while RTS pulses (EN LOW -> HIGH).

    The reset is BEST-EFFORT. If the board lacks the auto-reset circuit, or the
    OS/driver refuses the signal toggle, we log and continue — the link still
    comes up by streaming RC frames into the (already-running) module, the same
    way ElrsBuddy does. A reset failure must never prevent control.
    """
    ser = serial.Serial()
    ser.port = port
    ser.baudrate = baud
    ser.timeout = 0
    ser.write_timeout = config.SERIAL_WRITE_TIMEOUT_S
    ser.open()

    if config.ENABLE_ESP32_RESET:
        try:
            # Assert reset: EN low, GPIO0 high (normal-boot, NOT bootloader).
            ser.dtr = False
            ser.rts = True
            time.sleep(config.RESET_PULSE_MS / 1000.0)
            # Release reset: EN high -> chip boots its firmware.
            ser.dtr = False
            ser.rts = False
            time.sleep(config.BOOT_WAIT_S)
        except Exception as e:
            # Board without the auto-reset circuit, or a driver that rejects
            # setSignals. Not fatal — fall through to the streaming handshake.
            sys.stderr.write(
                f"\n[Init] ESP32 reset skipped ({e}); continuing without it. "
                "The link will still come up via the RC-stream handshake.\n")

    # Drop any boot-log junk so the CRSF parser starts clean.
    try:
        ser.reset_input_buffer()
    except Exception:
        pass
    return ser


class LinkMonitor:
    """Reads the serial port in a background thread, parses CRSF frames, and
    tracks the most recent RADIO_ID so the main loop can adopt the module's
    requested packet rate."""

    def __init__(self, ser):
        self.ser = ser
        self.parser = CRSFParser()
        self.lock = threading.Lock()
        self.last_radio_id = None      # dict from parse_radio_id, or None
        self.radio_id_count = 0
        self.frames_rx = 0
        self._last_rx_increase = 0.0   # monotonic time of last frames_rx bump
        self._last_frames_rx = 0
        self._stop = threading.Event()
        self._thread = None
        self.telemetry = TelemetryData()

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="LinkMonitor")
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=0.5)

    def _run(self):
        while not self._stop.is_set():
            try:
                data = self.ser.read(256)
            except Exception:
                time.sleep(0.05)
                continue
            if not data:
                time.sleep(0.005)
                continue
            for ftype, payload in self.parser.feed(data):
                with self.lock:
                    self.frames_rx += 1
                    self._last_rx_increase = time.monotonic()
                if ftype == CRSF_FRAMETYPE_RADIO_ID:
                    info = parse_radio_id(payload)
                    if info:
                        with self.lock:
                            self.last_radio_id = info
                            self.radio_id_count += 1
                self._dispatch_telemetry(ftype, payload)

    def get_status(self):
        """Snapshot of receive stats for the status line and handshake logic."""
        with self.lock:
            return {
                "frames_rx":      self.frames_rx,
                "radio_id_count": self.radio_id_count,
                "last_radio_id":  dict(self.last_radio_id) if self.last_radio_id else None,
            }

    def is_link_alive(self, timeout_s):
        """True if at least one CRSF frame was received from the module within
        the last `timeout_s` seconds. False before the first frame ever arrives."""
        with self.lock:
            if self._last_rx_increase == 0.0:
                return False
            return (time.monotonic() - self._last_rx_increase) <= timeout_s

    def _dispatch_telemetry(self, ftype, payload):
        """Route recognized telemetry frame types to their parsers."""
        if ftype == CRSF_FRAMETYPE_LINK_STATISTICS:
            parsed = parse_link_statistics(payload)
            if parsed:
                self.telemetry.update("link_statistics", parsed)
        elif ftype == CRSF_FRAMETYPE_BATTERY:
            parsed = parse_battery(payload)
            if parsed:
                self.telemetry.update("battery", parsed)
        elif ftype == CRSF_FRAMETYPE_GPS:
            parsed = parse_gps(payload)
            if parsed:
                self.telemetry.update("gps", parsed)
        elif ftype == CRSF_FRAMETYPE_ATTITUDE:
            parsed = parse_attitude(payload)
            if parsed:
                self.telemetry.update("attitude", parsed)
        elif ftype == CRSF_FRAMETYPE_FLIGHT_MODE:
            parsed = parse_flight_mode(payload)
            if parsed:
                self.telemetry.update("flight_mode", parsed)

    def get_telemetry(self):
        """Snapshot of all received telemetry data."""
        return self.telemetry.snapshot()

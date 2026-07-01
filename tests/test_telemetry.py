"""Tests for CRSF telemetry frame parsers and TelemetryData."""
import sys
import os
import struct
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crsf_tx.crsf_protocol import (
    parse_link_statistics, parse_battery, parse_gps,
    parse_attitude, parse_flight_mode, TelemetryData,
)


def test_parse_link_statistics_valid():
    """Valid LINK_STATISTICS payload should return all 6 fields."""
    # Payload after type byte: uplink_rssi_1, uplink_rssi_2, uplink_lq,
    # uplink_snr (signed), active_antenna, rf_mode, uplink_tx_power,
    # downlink_rssi, downlink_lq, downlink_snr (signed)
    payload = bytes([
        50,    # uplink RSSI ant1 (negated: -50 dBm)
        55,    # uplink RSSI ant2 (negated: -55 dBm)
        100,   # uplink LQ
        12,    # uplink SNR (signed int8, positive = good)
        0,     # active antenna
        4,     # rf_mode
        3,     # uplink TX power index
        60,    # downlink RSSI
        95,    # downlink LQ
        8,     # downlink SNR
    ])
    result = parse_link_statistics(payload)
    assert result is not None
    assert result["rssi_1"] == -50
    assert result["rssi_2"] == -55
    assert result["link_quality"] == 100
    assert result["snr"] == 12
    assert result["rf_mode"] == 4


def test_parse_link_statistics_too_short():
    """Payload shorter than expected should return None."""
    result = parse_link_statistics(bytes([50, 55]))
    assert result is None


def test_parse_battery_valid():
    """Valid BATTERY payload should return voltage, current, remaining."""
    # Payload: voltage (big-endian u16, dV), current (big-endian u16, dA),
    # capacity (big-endian u24, mAh), remaining (u8, %)
    voltage_dv = 112  # 11.2V
    current_da = 21   # 2.1A
    capacity = 1500   # mAh
    remaining = 78    # %
    payload = struct.pack(">HH", voltage_dv, current_da)
    payload += capacity.to_bytes(3, "big")
    payload += bytes([remaining])
    result = parse_battery(payload)
    assert result is not None
    assert abs(result["voltage"] - 11.2) < 0.01
    assert abs(result["current"] - 2.1) < 0.01
    assert result["remaining"] == 78


def test_parse_battery_too_short():
    result = parse_battery(bytes([0, 1]))
    assert result is None


def test_parse_gps_valid():
    """Valid GPS payload should return lat, lon, alt, speed, sats."""
    # Payload: lat (i32 BE, 1e-7 deg), lon (i32 BE, 1e-7 deg),
    # speed (u16 BE, cm/s), heading (u16 BE, 0.01 deg),
    # alt (u16 BE, m + 1000m offset), sats (u8)
    lat = int(31.2 * 1e7)
    lon = int(29.9 * 1e7)
    speed_cms = 500  # 5.0 m/s
    heading = 18000  # 180.00 deg
    alt_offset = 1120  # 120m + 1000m offset
    sats = 8
    payload = struct.pack(">iiHHHB", lat, lon, speed_cms, heading, alt_offset, sats)
    result = parse_gps(payload)
    assert result is not None
    assert abs(result["lat"] - 31.2) < 0.001
    assert abs(result["lon"] - 29.9) < 0.001
    assert abs(result["speed"] - 5.0) < 0.01
    assert abs(result["alt"] - 120.0) < 0.1
    assert result["sats"] == 8


def test_parse_gps_too_short():
    result = parse_gps(bytes([0, 1, 2, 3]))
    assert result is None


def test_parse_attitude_valid():
    """Valid ATTITUDE payload should return pitch, roll, yaw in radians."""
    # Payload: pitch (i16 BE, radians * 10000), roll (i16 BE), yaw (i16 BE)
    pitch_raw = int(0.15 * 10000)  # 0.15 rad
    roll_raw = int(-0.10 * 10000)  # -0.10 rad
    yaw_raw = int(1.57 * 10000)    # 1.57 rad
    payload = struct.pack(">hhh", pitch_raw, roll_raw, yaw_raw)
    result = parse_attitude(payload)
    assert result is not None
    assert abs(result["pitch"] - 0.15) < 0.001
    assert abs(result["roll"] - (-0.10)) < 0.001
    assert abs(result["yaw"] - 1.57) < 0.001


def test_parse_attitude_too_short():
    result = parse_attitude(bytes([0, 1]))
    assert result is None


def test_parse_flight_mode_valid():
    """Valid FLIGHT_MODE payload should return the mode string."""
    mode_str = "ACRO"
    payload = mode_str.encode("ascii") + b"\x00"
    result = parse_flight_mode(payload)
    assert result is not None
    assert result["flight_mode"] == "ACRO"


def test_parse_flight_mode_empty():
    result = parse_flight_mode(b"")
    assert result is None


def test_telemetry_data_snapshot_empty():
    """Fresh TelemetryData snapshot should have all None values."""
    td = TelemetryData()
    snap = td.snapshot()
    assert snap["rssi_1"] is None
    assert snap["battery_voltage"] is None
    assert snap["flight_mode"] is None


def test_telemetry_data_update_link_stats():
    """Updating with link statistics should populate those fields."""
    td = TelemetryData()
    td.update("link_statistics", {
        "rssi_1": -50, "rssi_2": -55, "link_quality": 100,
        "snr": 12, "tx_power": 100, "rf_mode": 4,
    })
    snap = td.snapshot()
    assert snap["rssi_1"] == -50
    assert snap["link_quality"] == 100
    assert snap["battery_voltage"] is None  # untouched


def test_telemetry_data_update_battery():
    """Updating with battery data should populate those fields."""
    td = TelemetryData()
    td.update("battery", {"voltage": 11.2, "current": 2.1, "remaining": 78})
    snap = td.snapshot()
    assert abs(snap["battery_voltage"] - 11.2) < 0.01
    assert snap["battery_remaining"] == 78


def test_telemetry_data_thread_safe():
    """Concurrent updates should not corrupt data."""
    td = TelemetryData()
    errors = []

    def writer():
        for i in range(1000):
            td.update("link_statistics", {
                "rssi_1": -50, "rssi_2": -55, "link_quality": i % 101,
                "snr": 12, "tx_power": 100, "rf_mode": 4,
            })

    def reader():
        for _ in range(1000):
            snap = td.snapshot()
            if snap["rssi_1"] is not None and snap["rssi_1"] != -50:
                errors.append(f"unexpected rssi_1: {snap['rssi_1']}")

    t1 = threading.Thread(target=writer)
    t2 = threading.Thread(target=reader)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert errors == []

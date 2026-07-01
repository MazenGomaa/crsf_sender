"""
crsf_protocol — CRSF (Crossfire) wire protocol primitives.

This module is the protocol bedrock: it has ZERO dependencies on the rest of the
application (no config, no hardware, no threading) so it can be unit-tested in
isolation and reused anywhere. Everything here is about turning channel values
into valid CRSF frames and parsing frames back out.

CRSF basics used by this app:
  - A frame is:  [SYNC][LEN][TYPE][payload...][CRC8]
  - LEN counts TYPE + payload + CRC (i.e. everything after LEN).
  - CRC8 is DVB-S2 (poly 0xD5) over TYPE + payload (NOT over SYNC or LEN).
  - RC channels are 16 values packed 11 bits each into a 22-byte payload.

Channel value units:
  - "us" (microseconds, ~988..2012) is the human-facing RC convention.
  - "crsf" (172..1811) is the on-the-wire 11-bit value. 992 == center (1500us).
"""

# ---------------------------------------------------------------------------
# Wire constants
# ---------------------------------------------------------------------------
CRSF_SYNC_BYTE                    = 0xC8
CRSF_FRAMETYPE_RC_CHANNELS_PACKED = 0x16
CRSF_FRAMETYPE_RADIO_ID           = 0x3A
CRSF_FRAMETYPE_LINK_STATISTICS    = 0x14
CRSF_FRAMETYPE_BATTERY            = 0x08
CRSF_FRAMETYPE_GPS                = 0x02
CRSF_FRAMETYPE_ATTITUDE           = 0x1E
CRSF_FRAMETYPE_FLIGHT_MODE        = 0x21
CRSF_OPENTX_SYNC_SUBTYPE          = 0x10

# A packed RC frame is always exactly this many bytes:
#   SYNC(1) + LEN(1) + TYPE(1) + payload(22) + CRC(1) = 26
CRSF_FRAME_LEN     = 26
CRSF_RC_PAYLOAD_LEN = 22
CRSF_RC_LEN_BYTE   = 24   # value of the LEN field for an RC frame (TYPE+payload+CRC)

# 11-bit channel value range. These are the actual values sent on the wire.
CRSF_MIN = 172    # ~988 us
CRSF_MID = 992    # ~1500 us (stick/aux center)
CRSF_MAX = 1811   # ~2012 us

# Endpoints of the microsecond convention used for conversion.
_US_MIN = 988
_US_MAX = 2012


# ---------------------------------------------------------------------------
# Value conversions (us <-> crsf)
# ---------------------------------------------------------------------------
def us_to_crsf(us):
    """Convert a microsecond RC value (~988..2012) to an 11-bit CRSF value,
    clamped into the valid CRSF range."""
    val = int(round((us - _US_MIN) * (CRSF_MAX - CRSF_MIN) / (_US_MAX - _US_MIN) + CRSF_MIN))
    return max(CRSF_MIN, min(CRSF_MAX, val))


def crsf_to_us(crsf):
    """Convert an 11-bit CRSF value back to microseconds (inverse of us_to_crsf)."""
    return int(round((crsf - CRSF_MIN) * (_US_MAX - _US_MIN) / (CRSF_MAX - CRSF_MIN) + _US_MIN))


# ---------------------------------------------------------------------------
# CRC8 (DVB-S2, poly 0xD5) — table-driven
# ---------------------------------------------------------------------------
def _build_crc8_table():
    table = []
    for i in range(256):
        crc = i
        for _ in range(8):
            crc = ((crc << 1) ^ 0xD5) & 0xFF if (crc & 0x80) else ((crc << 1) & 0xFF)
        table.append(crc)
    return table

_CRC8_TABLE = _build_crc8_table()


def crc8_dvb_s2(data):
    """DVB-S2 CRC8 over `data`. For an RC frame this is computed over
    TYPE + payload (bytes [2:25]), matching the CRSF spec and ElrsBuddy."""
    crc = 0
    for b in data:
        crc = _CRC8_TABLE[crc ^ b]
    return crc


# ---------------------------------------------------------------------------
# RC frame builder
# ---------------------------------------------------------------------------
def build_rc_frame(channels, out=None):
    """Pack 16 channel values into a CRSF RC_CHANNELS_PACKED frame.

    `channels` : iterable of 16 CRSF values (172..1811).
    `out`      : optional caller-owned 26-byte bytearray. Passing a per-thread
                 buffer avoids any sharing between threads, so a frame can never
                 be torn by a concurrent writer. If None, a fresh buffer is
                 allocated (safe, but allocates on every call).

    Returns the populated bytearray.
    """
    F = bytearray(CRSF_FRAME_LEN) if out is None else out
    F[0] = CRSF_SYNC_BYTE
    F[1] = CRSF_RC_LEN_BYTE
    F[2] = CRSF_FRAMETYPE_RC_CHANNELS_PACKED
    bits = 0; nbits = 0; idx = 3
    for c in channels:
        bits |= (int(c) & 0x07FF) << nbits   # mask to 11 bits
        nbits += 11
        while nbits >= 8:
            F[idx] = bits & 0xFF
            bits >>= 8; nbits -= 8; idx += 1
    F[CRSF_FRAME_LEN - 1] = crc8_dvb_s2(memoryview(F)[2:CRSF_FRAME_LEN - 1])
    return F


# ---------------------------------------------------------------------------
# Incoming frame parser
# ---------------------------------------------------------------------------
class CRSFParser:
    """Stateful byte-stream parser for frames coming FROM the module.

    Feed it raw bytes with feed(); it yields (frame_type, payload) tuples for
    each complete, CRC-valid frame. Garbage and partial frames are handled
    gracefully (it resyncs on the next valid sync byte)."""

    # Valid leading bytes for frames we expect from a TX module / radio.
    VALID_SYNCS = (0xC8, 0xEA, 0xEE)

    def __init__(self):
        self.buf = bytearray()

    def feed(self, data):
        """Append `data` and yield (type, payload_after_type) for each complete
        valid frame now available. `payload_after_type` excludes the CRC byte."""
        if not data:
            return
        self.buf.extend(data)
        while True:
            buf = self.buf
            # Drop leading garbage in a single scan until a plausible sync byte.
            skip = 0
            while skip < len(buf) and buf[skip] not in self.VALID_SYNCS:
                skip += 1
            if skip:
                del buf[:skip]
            if len(buf) < 4:
                return
            length = buf[1]
            if length < 2 or length > 62:   # implausible length -> drop sync, resync
                del buf[:1]
                continue
            total = length + 2              # SYNC + LEN + (length bytes)
            if len(buf) < total:
                return                      # frame not fully arrived yet
            body = bytes(buf[2:total - 1])  # TYPE + payload (CRC excluded)
            crc_recv = buf[total - 1]
            if crc8_dvb_s2(body) == crc_recv:
                yield body[0], body[1:]     # (type, payload-after-type)
                del buf[:total]
            else:
                del buf[:1]                 # bad CRC -> drop sync, resync


def parse_radio_id(payload):
    """Decode an OpenTX-sync RADIO_ID (0x3A) payload into timing info.

    Layout (after the TYPE byte): [dest][orig][subtype=0x10][period_be_u32][offset_be_i32]
    Returns {rate_hz, period_us, offset_us} or None if it isn't a valid sync."""
    if len(payload) < 11:
        return None
    if payload[2] != CRSF_OPENTX_SYNC_SUBTYPE:
        return None
    period_100ns = int.from_bytes(payload[3:7], "big")
    offset_100ns = int.from_bytes(payload[7:11], "big", signed=True)
    if period_100ns <= 0:
        return None
    period_us = period_100ns / 10.0
    return {
        "rate_hz":   1_000_000.0 / period_us,
        "period_us": period_us,
        "offset_us": offset_100ns / 10.0,
    }


def parse_link_statistics(payload):
    """Decode a LINK_STATISTICS (0x14) payload.
    Returns dict with rssi_1, rssi_2, link_quality, snr, tx_power, rf_mode or None."""
    if len(payload) < 10:
        return None
    import struct
    rssi_1 = -payload[0]           # stored as positive, meaning is negative dBm
    rssi_2 = -payload[1]
    lq = payload[2]
    snr = struct.unpack_from("b", payload, 3)[0]  # signed int8
    rf_mode = payload[5]
    tx_power = payload[6]
    return {
        "rssi_1": rssi_1, "rssi_2": rssi_2, "link_quality": lq,
        "snr": snr, "tx_power": tx_power, "rf_mode": rf_mode,
    }


def parse_battery(payload):
    """Decode a BATTERY_SENSOR (0x08) payload.
    Returns dict with voltage (V), current (A), remaining (%) or None."""
    if len(payload) < 8:
        return None
    import struct
    voltage_dv, current_da = struct.unpack_from(">HH", payload, 0)
    remaining = payload[7]
    return {
        "voltage": voltage_dv / 10.0,
        "current": current_da / 10.0,
        "remaining": remaining,
    }


def parse_gps(payload):
    """Decode a GPS (0x02) payload.
    Returns dict with lat, lon (deg), alt (m), speed (m/s), sats or None."""
    if len(payload) < 15:
        return None
    import struct
    lat_raw, lon_raw = struct.unpack_from(">ii", payload, 0)
    speed_cms, _heading, alt_offset, sats = struct.unpack_from(">HHHB", payload, 8)
    return {
        "lat": lat_raw / 1e7,
        "lon": lon_raw / 1e7,
        "speed": speed_cms / 100.0,
        "alt": alt_offset - 1000.0,
        "sats": sats,
    }


def parse_attitude(payload):
    """Decode an ATTITUDE (0x1E) payload.
    Returns dict with pitch, roll, yaw in radians or None."""
    if len(payload) < 6:
        return None
    import struct
    pitch_raw, roll_raw, yaw_raw = struct.unpack_from(">hhh", payload, 0)
    return {
        "pitch": pitch_raw / 10000.0,
        "roll": roll_raw / 10000.0,
        "yaw": yaw_raw / 10000.0,
    }


def parse_flight_mode(payload):
    """Decode a FLIGHT_MODE (0x21) payload.
    Returns dict with flight_mode string or None."""
    if len(payload) < 1:
        return None
    try:
        mode = payload.rstrip(b"\x00").decode("ascii")
    except (UnicodeDecodeError, ValueError):
        return None
    return {"flight_mode": mode}


def safe_channels_state():
    """The flight-safe default channel set: sticks centered, throttle MIN,
    AUX1 (arm) LOW/disarmed, everything else centered. Sent during handshake
    and on shutdown so the module never sees an armed/high-throttle state from
    us unless the operator explicitly commands it."""
    ch = [CRSF_MID] * 16
    ch[2] = CRSF_MIN  # CH3 throttle low
    ch[4] = CRSF_MIN  # CH5 AUX1 disarmed
    return ch


# ---------------------------------------------------------------------------
# Telemetry accumulator
# ---------------------------------------------------------------------------
import threading as _threading

class TelemetryData:
    """Thread-safe telemetry accumulator. Updated by LinkMonitor, read by the viewer."""

    _FIELDS = (
        "rssi_1", "rssi_2", "link_quality", "snr", "tx_power", "rf_mode",
        "battery_voltage", "battery_current", "battery_remaining",
        "gps_lat", "gps_lon", "gps_alt", "gps_speed", "gps_sats",
        "attitude_pitch", "attitude_roll", "attitude_yaw",
        "flight_mode",
    )

    _UPDATE_MAP = {
        "link_statistics": {
            "rssi_1": "rssi_1", "rssi_2": "rssi_2",
            "link_quality": "link_quality", "snr": "snr",
            "tx_power": "tx_power", "rf_mode": "rf_mode",
        },
        "battery": {
            "voltage": "battery_voltage", "current": "battery_current",
            "remaining": "battery_remaining",
        },
        "gps": {
            "lat": "gps_lat", "lon": "gps_lon", "alt": "gps_alt",
            "speed": "gps_speed", "sats": "gps_sats",
        },
        "attitude": {
            "pitch": "attitude_pitch", "roll": "attitude_roll",
            "yaw": "attitude_yaw",
        },
        "flight_mode": {
            "flight_mode": "flight_mode",
        },
    }

    def __init__(self):
        self.lock = _threading.Lock()
        for f in self._FIELDS:
            setattr(self, f, None)

    def update(self, category, data):
        mapping = self._UPDATE_MAP.get(category)
        if not mapping:
            return
        with self.lock:
            for src_key, attr in mapping.items():
                if src_key in data:
                    setattr(self, attr, data[src_key])

    def snapshot(self):
        with self.lock:
            return {f: getattr(self, f) for f in self._FIELDS}

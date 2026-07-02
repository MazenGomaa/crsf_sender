"""Tests for viewer helpers — find_ffmpeg, parse_stream_port, classify_source."""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crsf_tx.viewer import parse_stream_port, classify_source


def test_parse_stream_port_standard():
    assert parse_stream_port("udp://@0.0.0.0:5600") == 5600


def test_parse_stream_port_custom():
    assert parse_stream_port("udp://@0.0.0.0:9000") == 9000


def test_parse_stream_port_fallback():
    assert parse_stream_port("udp://@0.0.0.0") == 5600


def test_classify_source_camera():
    assert classify_source(0) == "camera"
    assert classify_source(1) == "camera"
    assert classify_source("cam:Integrated Camera") == "camera"
    assert classify_source("cam:/dev/video0") == "camera"


def test_classify_source_openhd_udp():
    import crsf_tx.config as cfg
    orig = cfg.OPENHD_ENABLED
    try:
        cfg.OPENHD_ENABLED = True
        assert classify_source("udp://@0.0.0.0:5600") == "openhd"
    finally:
        cfg.OPENHD_ENABLED = orig


def test_classify_source_generic_udp_no_openhd():
    import crsf_tx.config as cfg
    orig = cfg.OPENHD_ENABLED
    try:
        cfg.OPENHD_ENABLED = False
        assert classify_source("udp://@0.0.0.0:5600") == "generic"
    finally:
        cfg.OPENHD_ENABLED = orig


def test_classify_source_rtsp():
    assert classify_source("rtsp://192.168.1.1/stream") == "generic"


def test_classify_source_none_is_telemetry_only():
    assert classify_source(None) == "telemetry_only"

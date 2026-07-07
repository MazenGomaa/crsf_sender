"""Tests for viewer helpers — find_ffmpeg, parse_stream_port, classify_source."""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crsf_tx.viewer import parse_stream_port, classify_source, StreamViewer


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


def test_camera_commands_are_low_latency():
    """Regression: the camera ffplay command had no low-latency flags, which
    buffered ~1s of video before display."""
    ffmpeg_cmd, ffplay_cmd = StreamViewer._camera_commands(
        "ffmpeg", "ffplay", "Integrated Camera", 640, 480)
    play = " ".join(ffplay_cmd)
    assert "-fflags nobuffer" in play
    assert "-flags low_delay" in play
    assert "-analyzeduration 0" in play
    assert "setpts=0" in play
    assert "-f nut" in play              # declared format -> near-zero probe
    assert "-framedrop" in play
    feed = " ".join(ffmpeg_cmd)
    assert "-fflags nobuffer" in feed
    assert "-flush_packets 1" in feed
    assert ffmpeg_cmd[-1] == "pipe:1"

"""Tests for gamepad pure functions — deadzone, proportional, ramp, button actions."""
import sys
import os
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crsf_tx.gamepad import (
    apply_deadzone, proportional_crsf, ramp_integrate, apply_button_action,
)
from crsf_tx.channel_state import ChannelState
from crsf_tx.crsf_protocol import CRSF_MIN, CRSF_MID, CRSF_MAX, us_to_crsf
from crsf_tx import config


class FakeMonitor:
    """Minimal fake for LinkMonitor to test pre-arm gate."""
    def __init__(self, link_alive=True, radio_id_count=1):
        self._link_alive = link_alive
        self._radio_id_count = radio_id_count

    def is_link_alive(self, timeout):
        return self._link_alive

    def get_status(self):
        return {"radio_id_count": self._radio_id_count}


def test_deadzone_filters_small_values():
    """Values within deadzone should return 0.0."""
    assert apply_deadzone(0.0, 0.05) == 0.0
    assert apply_deadzone(0.04, 0.05) == 0.0
    assert apply_deadzone(-0.03, 0.05) == 0.0


def test_deadzone_rescaling_no_jump():
    """Value just outside deadzone should be near 0.0, not a large jump."""
    result = apply_deadzone(0.06, 0.05)
    assert 0.0 < result < 0.02


def test_deadzone_full_range():
    """Full deflection (1.0) should return 1.0 after deadzone rescaling."""
    result = apply_deadzone(1.0, 0.05)
    assert abs(result - 1.0) < 0.001
    result_neg = apply_deadzone(-1.0, 0.05)
    assert abs(result_neg - (-1.0)) < 0.001


def test_proportional_axis_center():
    """Axis 0.0 should produce CRSF_MID."""
    result = proportional_crsf(0.0, False, 0.05)
    assert result == CRSF_MID


def test_proportional_axis_full_deflection():
    """Axis +/-1.0 should produce CRSF_MID +/- STICK_DEFLECTION."""
    right = proportional_crsf(1.0, False, 0.05)
    left = proportional_crsf(-1.0, False, 0.05)
    assert right == CRSF_MID + config.STICK_DEFLECTION
    assert left == CRSF_MID - config.STICK_DEFLECTION


def test_proportional_axis_inverted():
    """Inverted axis should flip the sign."""
    normal = proportional_crsf(1.0, False, 0.05)
    inverted = proportional_crsf(1.0, True, 0.05)
    assert normal > CRSF_MID
    assert inverted < CRSF_MID
    assert normal - CRSF_MID == CRSF_MID - inverted


def test_throttle_ramp_integrates():
    """Ramp axis should accumulate over multiple ticks."""
    current = float(CRSF_MID)
    for _ in range(10):
        current = ramp_integrate(1.0, current, False, 0.05, 0.01)
    assert current > CRSF_MID


def test_throttle_ramp_holds_at_center():
    """Axis 0.0 should leave throttle unchanged."""
    current = 500.0
    result = ramp_integrate(0.0, current, False, 0.05, 0.01)
    assert result == current


def test_throttle_ramp_clamps():
    """Throttle must stay within CRSF_MIN-CRSF_MAX."""
    current = float(CRSF_MAX) - 1.0
    for _ in range(1000):
        current = ramp_integrate(1.0, current, False, 0.0, 0.01)
    assert current <= float(CRSF_MAX)

    current = float(CRSF_MIN) + 1.0
    for _ in range(1000):
        current = ramp_integrate(-1.0, current, False, 0.0, 0.01)
    assert current >= float(CRSF_MIN)


def test_button_set_action():
    """Button set action should write channel value."""
    state = ChannelState()
    monitor = FakeMonitor()
    stop = threading.Event()
    apply_button_action(state, ("set", 6, 2000), monitor, stop)
    assert state.get_crsf(6) == us_to_crsf(2000)


def test_button_toggle_action():
    """Button toggle should flip between two values."""
    state = ChannelState()
    monitor = FakeMonitor()
    stop = threading.Event()
    state.set_us(7, 1000)
    apply_button_action(state, ("toggle", 7, 1000, 2000), monitor, stop)
    assert state.get_crsf(7) == us_to_crsf(2000)
    apply_button_action(state, ("toggle", 7, 1000, 2000), monitor, stop)
    assert state.get_crsf(7) == us_to_crsf(1000)


def test_button_arm_blocked_without_link():
    """Arm button should be refused when link is not healthy."""
    state = ChannelState()
    monitor = FakeMonitor(link_alive=False, radio_id_count=0)
    stop = threading.Event()
    state.set_us(5, 1000)
    apply_button_action(state, ("set", 5, 2000), monitor, stop)
    assert state.get_crsf(5) == us_to_crsf(1000)


def test_button_quit_sets_stop():
    """Quit action should set the stop event."""
    state = ChannelState()
    monitor = FakeMonitor()
    stop = threading.Event()
    assert not stop.is_set()
    apply_button_action(state, ("quit",), monitor, stop)
    assert stop.is_set()

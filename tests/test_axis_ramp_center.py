"""Tests for axis_ramp_center action type — ramp-up, deflection clamp, ramp-down."""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crsf_tx.channel_state import ChannelState
from crsf_tx.control import apply_held
from crsf_tx.crsf_protocol import CRSF_MID, us_to_crsf
from crsf_tx import config


def _make_state_with_held(key, action):
    """Create a ChannelState and add a held key with the given action."""
    state = ChannelState()
    state.add_held(key, action)
    return state


def test_axis_ramp_center_ramps_up():
    """Channel should increase over multiple ticks, not snap to target."""
    action = ("axis_ramp_center", 1, 2000)
    state = _make_state_with_held("right", action)
    initial = state.get_crsf(1)
    assert initial == CRSF_MID

    apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)
    after_one = state.get_crsf(1)
    assert after_one > CRSF_MID, "should have moved from center"

    target_crsf = us_to_crsf(2000)
    clamped_target = min(target_crsf, CRSF_MID + config.STICK_DEFLECTION)
    assert after_one < clamped_target, "should NOT have snapped to full deflection"


def test_axis_ramp_center_clamps_deflection():
    """Channel must never exceed CRSF_MID +/- STICK_DEFLECTION."""
    action = ("axis_ramp_center", 1, 2000)
    state = _make_state_with_held("right", action)
    max_val = CRSF_MID + config.STICK_DEFLECTION

    for _ in range(500):
        apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)

    assert state.get_crsf(1) <= max_val


def test_axis_ramp_center_ramps_down_on_release():
    """After key release, channel should ramp toward center, not snap."""
    action = ("axis_ramp_center", 1, 2000)
    state = _make_state_with_held("right", action)

    for _ in range(100):
        apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)
    deflected = state.get_crsf(1)
    assert deflected > CRSF_MID

    state.remove_held("right")
    apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)
    after_release = state.get_crsf(1)

    assert after_release < deflected, "should have moved back toward center"
    assert after_release > CRSF_MID, "should NOT have snapped instantly to center"


def test_axis_ramp_center_reaches_center():
    """After enough ticks with no key held, channel arrives exactly at CRSF_MID."""
    action = ("axis_ramp_center", 1, 2000)
    state = _make_state_with_held("right", action)

    for _ in range(100):
        apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)
    state.remove_held("right")

    for _ in range(500):
        apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)

    assert state.get_crsf(1) == CRSF_MID


def test_ramp_up_and_down_rates_independent():
    """Different up/down rates should produce different ramp durations."""
    original_up = config.STICK_RAMP_UP_PER_SEC
    original_down = config.STICK_RAMP_DOWN_PER_SEC
    try:
        config.STICK_RAMP_UP_PER_SEC = 6000
        config.STICK_RAMP_DOWN_PER_SEC = 1500

        action = ("axis_ramp_center", 1, 2000)
        state = _make_state_with_held("right", action)

        # NOTE: tick count deliberately kept small enough that neither ramp
        # saturates against the +/-STICK_DEFLECTION clamp (700 units). With
        # up=6000/s and down=1500/s at dt=0.01s, 10 ticks moves the fast ramp
        # 600 units and the slow ramp 150 units -- both well under the 700
        # clamp, so the comparison below reflects the rate difference rather
        # than both ramps hitting the same saturated endpoint.
        for _ in range(10):
            apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)
        deflected = state.get_crsf(1)

        state.remove_held("right")
        for _ in range(10):
            apply_held(state, 0.01, config.THROTTLE_STEP_PER_SEC)
        after_down = state.get_crsf(1)

        distance_up = deflected - CRSF_MID
        distance_down = deflected - after_down
        assert distance_up > distance_down, (
            "faster up-rate should cover more distance than slower down-rate "
            "in the same number of ticks"
        )
    finally:
        config.STICK_RAMP_UP_PER_SEC = original_up
        config.STICK_RAMP_DOWN_PER_SEC = original_down

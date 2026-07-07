"""dispatch_action — shared tap-action logic (arm gate, disarm rule, toggle)."""

import pytest

from crsf_tx import config
from crsf_tx.channel_state import ChannelState
from crsf_tx.control import dispatch_action
from crsf_tx.crsf_protocol import us_to_crsf


class FakeMonitor:
    def __init__(self, alive=True, radio_ids=1):
        self._alive = alive
        self._radio_ids = radio_ids

    def is_link_alive(self, timeout_s):
        return self._alive

    def get_status(self):
        return {"frames_rx": 0, "radio_id_count": self._radio_ids,
                "last_radio_id": None}


@pytest.fixture
def state():
    return ChannelState()


def test_set_applies_value(state):
    assert dispatch_action(("set", 6, 1500), state, FakeMonitor()) is True
    assert state.get_crsf(6) == us_to_crsf(1500)


def test_arm_blocked_when_link_dead(state, monkeypatch):
    monkeypatch.setattr(config, "REQUIRE_LINK_FOR_ARM", True)
    before = state.get_crsf(config.ARM_CHANNEL)
    handled = dispatch_action(
        ("set", config.ARM_CHANNEL, config.ARM_VALUE),
        state, FakeMonitor(alive=False))
    assert handled is True                      # handled (refused), not passed on
    assert state.get_crsf(config.ARM_CHANNEL) == before


def test_arm_allowed_when_link_healthy(state, monkeypatch):
    monkeypatch.setattr(config, "REQUIRE_LINK_FOR_ARM", True)
    dispatch_action(("set", config.ARM_CHANNEL, config.ARM_VALUE),
                    state, FakeMonitor(alive=True, radio_ids=3))
    assert state.get_crsf(config.ARM_CHANNEL) == us_to_crsf(config.ARM_VALUE)


def test_disarm_forces_throttle_min(state, monkeypatch):
    monkeypatch.setattr(config, "REQUIRE_LINK_FOR_ARM", False)
    state.set_us(3, 1800)
    dispatch_action(("set", config.ARM_CHANNEL, 1000), state, FakeMonitor())
    assert state.get_crsf(3) == us_to_crsf(988)


def test_toggle_picks_farther_value(state):
    state.set_us(8, 1000)
    dispatch_action(("toggle", 8, 1000, 2000), state, FakeMonitor())
    assert state.get_crsf(8) == us_to_crsf(2000)
    dispatch_action(("toggle", 8, 1000, 2000), state, FakeMonitor())
    assert state.get_crsf(8) == us_to_crsf(1000)


def test_center(state):
    state.set_us(3, 2000)
    dispatch_action(("center", 3), state, FakeMonitor())
    assert state.get_crsf(3) == us_to_crsf(1500)


def test_axis_and_quit_not_handled(state):
    assert dispatch_action(("axis_ramp", 3, 2000), state, FakeMonitor()) is False
    assert dispatch_action(("quit",), state, FakeMonitor()) is False

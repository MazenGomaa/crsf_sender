"""Flight tab — channel row selection and display update."""

import time

from crsf_tx import config
from crsf_tx.gui.flight_tab import FlightTab, channels_to_show
from crsf_tx.crsf_protocol import us_to_crsf


def test_channels_default_1_to_12():
    assert channels_to_show({}, {}, {}) == list(range(1, 13))


def test_high_channel_binding_extends_rows():
    kb = {"t": ("toggle", 14, 1000, 2000), "esc": ("quit",)}
    chans = channels_to_show(kb, {}, {})
    assert 14 in chans
    assert 13 not in chans          # only bound high channels appear


class FakeStats:
    sent = 500
    errs = 2
    t_start = time.monotonic() - 2.0


def test_update_display_sets_bars(qapp):
    tab = FlightTab()
    snapshot = [us_to_crsf(1500)] * 16
    snapshot[2] = us_to_crsf(988)  # CH3 throttle low
    tab.update_display(snapshot, {}, FakeStats(), armed=False, link_alive=True)
    assert tab._rows[3].bar.value() == 988
    assert tab._rows[1].bar.value() == 1500
    assert "DISARMED" in tab._status.text()
    assert "link ok" in tab._status.text()


def test_focus_banner_toggles(qapp):
    tab = FlightTab()
    assert tab._banner.isHidden()
    tab.set_focus_lost(True)
    assert not tab._banner.isHidden()
    tab.set_focus_lost(False)
    assert tab._banner.isHidden()

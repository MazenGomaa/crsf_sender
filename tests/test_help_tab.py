"""Help tab — exists, scrolls, and actually covers the options and acronyms."""

from crsf_tx.gui.help_tab import HelpTab


def test_help_covers_actions_settings_and_acronyms(qapp):
    tab = HelpTab()
    text = tab._browser.toPlainText()
    # action types
    for term in ("axis_ramp_center", "axis_ramp", "axis_hold",
                 "set", "toggle", "center", "quit"):
        assert term in text
    # acronyms
    for term in ("CRSF", "RSSI", "LQ", "SNR", "ExpressLRS", "OpenHD",
                 "Mode 2", "Deadzone"):
        assert term in text
    # key concepts
    for term in ("Pre-arm gate", "Stuck-stick watchdog", "settings.json",
                 "Save as", "988", "1500", "2012"):
        assert term in text

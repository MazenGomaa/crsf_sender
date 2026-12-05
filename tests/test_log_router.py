"""QtLogRouter — line-buffered stdout/stderr capture for the log panel."""

from crsf_tx.gui.log_panel import QtLogRouter


def test_buffers_partial_lines(qapp):
    router = QtLogRouter()
    lines = []
    router.line.connect(lines.append)
    router.write("hello ")
    router.write("world\npart")
    assert lines == ["hello world"]
    router.write("ial\n")
    assert lines == ["hello world", "partial"]


def test_carriage_return_treated_as_newline(qapp):
    router = QtLogRouter()
    lines = []
    router.line.connect(lines.append)
    router.write("\r  >> RADIO_ID received\n")
    assert lines == ["  >> RADIO_ID received"]


def test_blank_lines_dropped_and_flush_safe(qapp):
    router = QtLogRouter()
    lines = []
    router.line.connect(lines.append)
    router.write("\n\n  \n")
    router.flush()
    assert lines == []

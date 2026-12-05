"""ConnectWorker — serial open + handshake off the GUI thread."""

from crsf_tx.gui import workers


class FakeMonitor:
    def __init__(self, ser):
        self.started = False
        self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


def test_success_emits_connected(qapp, monkeypatch):
    fake_ser = object()
    monkeypatch.setattr(workers, "open_and_reset_esp32", lambda p, b: fake_ser)
    monkeypatch.setattr(workers, "LinkMonitor", FakeMonitor)
    monkeypatch.setattr(workers, "do_handshake", lambda s, m: 100.0)
    w = workers.ConnectWorker("COM9", 115200)
    results = []
    w.connected.connect(lambda s, m, r: results.append((s, m, r)))
    w.run()  # synchronous — no thread needed in tests
    assert len(results) == 1
    ser, monitor, rate = results[0]
    assert ser is fake_ser
    assert monitor.started
    assert rate == 100.0


def test_no_radio_id_falls_back_to_default_rate(qapp, monkeypatch):
    from crsf_tx import config
    monkeypatch.setattr(workers, "open_and_reset_esp32", lambda p, b: object())
    monkeypatch.setattr(workers, "LinkMonitor", FakeMonitor)
    monkeypatch.setattr(workers, "do_handshake", lambda s, m: None)
    w = workers.ConnectWorker("COM9", 115200)
    results = []
    w.connected.connect(lambda s, m, r: results.append(r))
    w.run()
    assert results == [float(config.DEFAULT_RUN_RATE_HZ)]


def test_open_failure_emits_failed_and_cleans_up(qapp, monkeypatch):
    def boom(port, baud):
        raise OSError("could not open port")
    monkeypatch.setattr(workers, "open_and_reset_esp32", boom)
    w = workers.ConnectWorker("COM9", 115200)
    errors = []
    w.failed.connect(errors.append)
    w.run()
    assert errors and "could not open port" in errors[0]

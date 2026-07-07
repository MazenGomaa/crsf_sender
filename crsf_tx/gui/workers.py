"""workers — QThread wrappers so slow serial work never blocks the GUI.

Opening the port + ESP32 reset + handshake takes several seconds; done on the
GUI thread it would freeze the window (the original GUI pitfall #4). On any failure
the worker cleans up its own ser/monitor before emitting `failed`.
"""

from PySide6.QtCore import QThread, Signal

from .. import config
from ..serial_link import open_and_reset_esp32, LinkMonitor
from ..control import do_handshake


class ConnectWorker(QThread):
    progress = Signal(str)
    connected = Signal(object, object, float)   # ser, monitor, rate_hz
    failed = Signal(str)

    def __init__(self, port, baud, parent=None):
        super().__init__(parent)
        self._port = port
        self._baud = baud

    def run(self):
        ser = None
        monitor = None
        try:
            self.progress.emit(f"Opening {self._port} @ {self._baud}...")
            ser = open_and_reset_esp32(self._port, self._baud)
            self.progress.emit("Starting link monitor...")
            monitor = LinkMonitor(ser)
            monitor.start()
            self.progress.emit("Handshake in progress...")
            rate = do_handshake(ser, monitor)
            rate_hz = float(rate) if rate else float(config.DEFAULT_RUN_RATE_HZ)
            self.connected.emit(ser, monitor, rate_hz)
        except Exception as e:
            if monitor is not None:
                monitor.stop()
            if ser is not None:
                try:
                    ser.close()
                except Exception:
                    pass
            self.failed.emit(str(e))

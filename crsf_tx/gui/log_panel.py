"""log_panel — routes the control core's stdout/stderr into the GUI.

Critical for the windowed .exe: there is no console, so every print/stderr
write from control.py, serial_link.py, viewer.py etc. must land here instead
of crashing into a closed stream. Emission is via a Qt signal, so writes from
background threads reach the widget on the GUI thread (queued connection).
"""

import sys

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QPlainTextEdit


class QtLogRouter(QObject):
    """File-like object; forwards complete lines as a Qt signal."""

    line = Signal(str)

    def __init__(self, echo=None):
        super().__init__()
        self._buf = ""
        self._echo = echo  # original stream, or None (windowed .exe)

    def write(self, text):
        if self._echo is not None:
            try:
                self._echo.write(text)
            except Exception:
                pass
        self._buf += str(text)
        while True:
            positions = [p for p in (self._buf.find("\n"), self._buf.find("\r"))
                         if p != -1]
            if not positions:
                break
            i = min(positions)
            chunk, self._buf = self._buf[:i], self._buf[i + 1:]
            if chunk.strip():
                self.line.emit(chunk)

    def flush(self):
        if self._echo is not None:
            try:
                self._echo.flush()
            except Exception:
                pass


def install_router():
    """Replace sys.stdout and sys.stderr with one router. Returns it.
    Callers must restore sys.__stdout__/__stderr__ on shutdown."""
    router = QtLogRouter(echo=sys.__stdout__)
    sys.stdout = router
    sys.stderr = router
    return router


class LogPanel(QPlainTextEdit):
    """Read-only scrolling log, capped so a long session can't eat memory."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setMaximumBlockCount(2000)

    def append_line(self, text):
        self.appendPlainText(text)

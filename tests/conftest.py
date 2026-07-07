import pytest


@pytest.fixture(scope="session")
def qapp():
    """One QApplication for all GUI tests (widgets require it)."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app

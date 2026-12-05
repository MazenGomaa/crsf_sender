"""Entry point: GUI by default, command-line version with --cli."""

import crsf_tx.app as app
from crsf_tx.__main__ import run


def test_default_opens_gui(monkeypatch):
    calls = []
    monkeypatch.setattr(app, "main_gui", lambda: calls.append("gui"))
    monkeypatch.setattr(app, "main", lambda: calls.append("cli"))
    run([])
    assert calls == ["gui"]


def test_cli_flag_runs_command_line(monkeypatch):
    calls = []
    monkeypatch.setattr(app, "main_gui", lambda: calls.append("gui"))
    monkeypatch.setattr(app, "main", lambda: calls.append("cli"))
    run(["--cli"])
    assert calls == ["cli"]


def test_cli_ctrl_c_is_clean(monkeypatch, capsys):
    def interrupted():
        raise KeyboardInterrupt
    monkeypatch.setattr(app, "main", interrupted)
    run(["--cli"])
    assert "Cancelled." in capsys.readouterr().out


def test_load_user_config_is_qt_free():
    import subprocess
    import sys
    code = ("import sys, crsf_tx.app as a; a.load_user_config(); "
            "sys.exit(1 if any(m.startswith('PySide6') for m in sys.modules) else 0)")
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0

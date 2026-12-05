# GUI + command-line merge

**Date:** 2026-12-05
**Status:** Implemented on `master`

## What changed

The PySide6 GUI built on the `ctlGUI` branch (see `2026-07-06-ctlgui-design.md`)
was merged into `master`, and the branch was deleted. The ctlGUI design had
dropped the terminal front end ("master keeps the CLI"); with one branch left,
the command-line version is kept next to the GUI instead.

## Decisions

- **GUI is the default.** `python run.py` and `python -m crsf_tx` open the
  window. `--cli` selects the command-line version (`crsf_tx/__main__.py`
  parses the flag; `crsf_tx/cli_entry.py` runs `app.main()`).
- **The command-line version needs no Qt.** `run.py --cli` does not install
  PySide6, and nothing on the CLI path imports it
  (`tests/test_entry.py::test_load_user_config_is_qt_free` checks this).
- **One configuration for both.** `app.load_user_config()` applies
  `settings.json` and the active keyboard/gamepad templates to `config`. Both
  `main()` and `main_gui()` call it, so settings and bindings made in the GUI
  also apply in the terminal. This is new for the CLI, which before read only
  `config.py` plus the legacy `keybindings.json` / `gamepad_mapping.json`
  (still honored).
- **Two builds.** `build.bat` / `build.sh` produce `dist/crsf_sender`
  (windowed GUI) and `dist/crsf_sender-cli` (console, `--exclude-module PySide6`).
  A windowed executable has no console, so the CLI cannot share it.
- **License.** MIT, in `LICENSE`.

## Not changed

The control core (`control.py`, `serial_link.py`, `channel_state.py`,
`gamepad.py`, `viewer.py`) is shared as-is. The CLI run modes and terminal
telemetry in `modes.py` and menus in `cli.py` are the same code as before the
ctlGUI branch, apart from the shared `control.dispatch_action` refactor.

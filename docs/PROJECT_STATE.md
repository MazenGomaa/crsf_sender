# Project state

Last updated: 2026-12-05. Update this file at the end of every work session.

## Where things stand

- **Status: finished** (2026-12-05). The owner has closed the project; no
  further work is planned. Reopen it only if the owner asks.
- **Branches:** `master` is the only branch. The `ctlGUI` branch (the PySide6 GUI)
  was merged into `master` on 2026-12-05 and deleted locally and on GitHub.
- **Repository:** github.com/MazenGomaa/crsf_sender, public (made public again on
  2026-12-05 after the history cleanup; `CLAUDE.md` stays committed by the
  owner's choice), MIT license
  (`LICENSE`, copyright Mazen Gomaa).
- **Front ends:** the GUI is the default (`python run.py`, `python -m crsf_tx`).
  The command-line version is kept on purpose (the owner asked for it) and runs
  with `--cli`. Design: `specs/2026-12-05-gui-cli-merge-design.md`.
- **Tracked personal files:** the owner's `settings.json` (last port COM16),
  `keymaps/keyboard/test1.json` and `crsf_sender.spec` are deliberately in git so
  a fresh clone restores the working setup. Commit changes to them on purpose.
- **Tests:** 106 pass (`python -m pytest tests/ -v`). The GUI tests need PySide6
  installed; without it 9 test files fail to load. On the owner's laptop
  PySide6 was installed into the global Python 3.14 on 2026-12-05 for this.

## Not verified

1. **The command-line version on real hardware.** Checked only up to the port
   scan ("No serial ports found", no module plugged in).
2. **The two-executable build.** `build.bat` / `build.sh` now make
   `dist/crsf_sender` (windowed GUI) and `dist/crsf_sender-cli` (console, no
   PySide6). Neither build script has been run since that change.

If the owner reports build or command-line problems, check these first.

## Local setup notes

- On the owner's machine the working copy lives under `Desktop\Projects`
  (moved there on 2026-12-04; a check after the move found no broken paths).
  The local folder may still have the repo's old name; renaming it is safe.

## History

| Date | What happened |
|---|---|
| 2026-07-01 | Smooth stick ramping, custom key bindings, gamepad input |
| 2026-07-06/07 | PySide6 GUI designed and built on the `ctlGUI` branch |
| 2026-12-04 | Working copy moved into `Desktop\Projects` |
| 2026-12-05 | `ctlGUI` merged into `master`, command-line version kept as `--cli`, MIT license added, branch deleted; repo made private |
| 2026-12-05 | Privacy rules added to CLAUDE.md. History rewritten and force-pushed: local user path removed, old placeholder author email replaced by the GitHub noreply address. Old clones must be re-cloned |
| 2026-12-05 | Repo made public again; README note on how it was built; project marked finished |
| 2026-12-05 | Renamed to `crsf_sender` (repo, app name, build outputs, `crsf_sender.spec`); all mentions of the predecessor project removed from the files, including its split-off design spec and plan. History rewritten and force-pushed so no commit mentions it either. Old clones must be re-cloned |

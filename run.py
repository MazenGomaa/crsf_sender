"""Launcher: check dependencies, auto-install if missing, then run crsf_tx.

    python run.py          GUI
    python run.py --cli    command-line version (does not need PySide6)
"""

import sys
import importlib
import subprocess

CLI = "--cli" in sys.argv[1:]

REQUIRED = {
    "serial": "pyserial",
    "pynput": "pynput",
    "pygame": "pygame",
}
if not CLI:
    REQUIRED["PySide6"] = "PySide6"

missing = []
for module, package in REQUIRED.items():
    try:
        importlib.import_module(module)
    except ImportError:
        missing.append(package)

if missing:
    print("Installing missing dependencies:", ", ".join(missing))
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install"] + missing,
    )
    print()

from crsf_tx.__main__ import run

try:
    run()
except KeyboardInterrupt:
    print("\nCancelled.")

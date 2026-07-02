"""Launcher: check dependencies, auto-install if missing, then run crsf_tx."""

import sys
import importlib
import subprocess

REQUIRED = {
    "serial": "pyserial",
    "pynput": "pynput",
    "pygame": "pygame",
}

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

from crsf_tx.app import main

try:
    main()
except KeyboardInterrupt:
    print("\nCancelled.")

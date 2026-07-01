"""Launcher: check dependencies then run crsf_tx."""

import sys
import importlib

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
    print("Missing dependencies:\n")
    for pkg in missing:
        print(f"  - {pkg}")
    print(f"\nInstall with:  pip install {' '.join(missing)}")
    sys.exit(1)

from crsf_tx.app import main

try:
    main()
except KeyboardInterrupt:
    print("\nCancelled.")

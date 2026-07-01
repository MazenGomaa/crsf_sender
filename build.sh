#!/usr/bin/env bash
# Build standalone executable with PyInstaller (--onedir)
# Output: dist/crsf_sender/crsf_sender
# Requires: pip install pyinstaller

set -e

python3 -m PyInstaller \
    --onedir \
    --console \
    --hidden-import pynput.keyboard._xorg \
    --hidden-import pynput.mouse._xorg \
    --hidden-import pygame \
    --name crsf_sender \
    crsf_tx/__main__.py

echo ""
echo "Done. Run: dist/crsf_sender/crsf_sender"

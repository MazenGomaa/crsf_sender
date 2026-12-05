#!/usr/bin/env bash
# Build standalone executable with PyInstaller (--onedir)
# Output: dist/crsf_sender/crsf_sender          (GUI, windowed)
#         dist/crsf_sender-cli/crsf_sender-cli  (command-line version, console)
# Requires: pip install pyinstaller
#
# Linux notes before running:
#   1. Serial permissions — add yourself to dialout, then re-login:
#        sudo usermod -a -G dialout $USER
#      Without this, opening /dev/ttyUSB0 fails with "permission denied".
#
#   2. pynput needs X11 — global key capture works on X11 but is restricted
#      on Wayland (keys may not register). Run from an X11 session, or keep
#      the terminal focused. Test/handshake modes don't need pynput.
#
#   3. Video viewer needs ffmpeg + ffplay on PATH:
#        sudo apt install ffmpeg
#      Or place binaries in the project root.

set -e

EXTRA_DATA=""
[ -f ffmpeg ] && EXTRA_DATA="$EXTRA_DATA --add-binary ffmpeg:."
[ -f ffplay ] && EXTRA_DATA="$EXTRA_DATA --add-binary ffplay:."

python3 -m PyInstaller \
    --onedir \
    --windowed \
    --hidden-import pynput.keyboard._xorg \
    --hidden-import pynput.mouse._xorg \
    --hidden-import pygame \
    $EXTRA_DATA \
    --name crsf_sender \
    crsf_tx/__main__.py

# Command-line version: console build, no Qt.
python3 -m PyInstaller \
    --onedir \
    --console \
    --hidden-import pynput.keyboard._xorg \
    --hidden-import pynput.mouse._xorg \
    --hidden-import pygame \
    --exclude-module PySide6 \
    $EXTRA_DATA \
    --name crsf_sender-cli \
    crsf_tx/cli_entry.py

echo ""
echo "Done. GUI: dist/crsf_sender/crsf_sender"
echo "      CLI: dist/crsf_sender-cli/crsf_sender-cli"

#!/usr/bin/env bash
# Build standalone executable with PyInstaller (--onedir)
# Output: dist/crsf_sender/crsf_sender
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

echo ""
echo "Done. Run: dist/crsf_sender/crsf_sender"

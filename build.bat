@echo off
REM Build standalone executable with PyInstaller (--onedir)
REM Output: dist\crsf_sender\crsf_sender.exe          (GUI, windowed)
REM         dist\crsf_sender-cli\crsf_sender-cli.exe  (command-line version, console)
REM Requires: pip install pyinstaller

set EXTRA_DATA=
if exist ffmpeg.exe set EXTRA_DATA=%EXTRA_DATA% --add-binary "ffmpeg.exe;."
if exist ffplay.exe set EXTRA_DATA=%EXTRA_DATA% --add-binary "ffplay.exe;."

py -m PyInstaller ^
    --onedir ^
    --windowed ^
    --hidden-import pynput.keyboard._win32 ^
    --hidden-import pynput.mouse._win32 ^
    --hidden-import pygame ^
    %EXTRA_DATA% ^
    --name crsf_sender ^
    crsf_tx\__main__.py

REM Command-line version: console build, no Qt.
py -m PyInstaller ^
    --onedir ^
    --console ^
    --hidden-import pynput.keyboard._win32 ^
    --hidden-import pynput.mouse._win32 ^
    --hidden-import pygame ^
    --exclude-module PySide6 ^
    %EXTRA_DATA% ^
    --name crsf_sender-cli ^
    crsf_tx\cli_entry.py

echo.
echo Done. GUI: dist\crsf_sender\crsf_sender.exe
echo       CLI: dist\crsf_sender-cli\crsf_sender-cli.exe
if not exist ffmpeg.exe (
    echo NOTE: ffmpeg/ffplay not found in project root. Video viewer requires them.
    echo       Run: python get_ffmpeg.py   or place ffmpeg.exe + ffplay.exe here.
)
pause

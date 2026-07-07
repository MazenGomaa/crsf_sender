@echo off
REM Build standalone executable with PyInstaller (--onedir)
REM Output: dist\crsf_sender\crsf_sender.exe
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

echo.
if exist ffmpeg.exe (
    echo Done. Run: dist\crsf_sender\crsf_sender.exe
) else (
    echo Done. Run: dist\crsf_sender\crsf_sender.exe
    echo NOTE: ffmpeg/ffplay not found in project root. Video viewer requires them.
    echo       Run: python get_ffmpeg.py   or place ffmpeg.exe + ffplay.exe here.
)
pause

@echo off
REM Build standalone executable with PyInstaller (--onedir)
REM Output: dist\crsf_sender\crsf_sender.exe
REM Requires: py -m pip install pyinstaller

py -m PyInstaller ^
    --onedir ^
    --console ^
    --hidden-import pynput.keyboard._win32 ^
    --hidden-import pynput.mouse._win32 ^
    --hidden-import pygame ^
    --name crsf_sender ^
    crsf_tx\__main__.py

echo.
echo Done. Run: dist\crsf_sender\crsf_sender.exe
pause

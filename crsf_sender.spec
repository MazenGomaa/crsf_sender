# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['crsf_tx\\__main__.py'],
    pathex=[],
    binaries=[('ffmpeg.exe', '.'), ('ffplay.exe', '.')],
    datas=[],
    hiddenimports=['pynput.keyboard._win32', 'pynput.mouse._win32', 'pygame'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='crsf_sender',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='crsf_sender',
)

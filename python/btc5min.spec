# PyInstaller spec: build a folder you can copy to any PC (no Python needed).
# Run from python/:  pyinstaller btc5min.spec
# Output: dist/btc5min/  (copy this whole folder to the other computer)

a = Analysis(
    ['main_btc_5min.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('config.py', '.'),
        ('btc_data.py', '.'),
    ],
    hiddenimports=['config', 'btc_data', 'httpx', 'dotenv', 'py_clob_client'],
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
    name='btc5min',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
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
    name='btc5min',
)

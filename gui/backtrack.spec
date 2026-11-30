# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building a standalone Backtrack executable."""

import sys
from pathlib import Path

block_cipher = None

SPEC_DIR = Path(SPECPATH).resolve()
SRC_DIR = SPEC_DIR / "src"
ENTRY = SRC_DIR / "anigit_gui" / "app.py"

datas = [
    (str(SRC_DIR / "anigit_gui" / "resources" / "fake_data"), "anigit_gui/resources/fake_data"),
    (str(SRC_DIR / "anigit_gui" / "resources" / "placeholders"), "anigit_gui/resources/placeholders"),
]

a = Analysis(
    [str(ENTRY)],
    pathex=[str(SRC_DIR)],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "anigit_gui",
        "anigit_gui.app",
        "anigit_gui.main_window",
        "anigit_gui.fake_backend",
        "anigit_gui.backend_api",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "scipy", "pandas"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="Backtrack",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

if sys.platform == "darwin":
    app = BUNDLE(
        exe,
        name="Backtrack.app",
        icon=None,
        bundle_identifier="id.ac.ui.hci.backtrack",
    )

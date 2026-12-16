# -*- mode: python ; coding: utf-8 -*-
# Build a standalone handson.exe:
#   uv run pyinstaller handson.spec
#
# Note: rapidocr-onnxruntime ships ONNX models that must be bundled as data.

from PyInstaller.utils.hooks import collect_data_files

datas = collect_data_files('rapidocr_onnxruntime') + [('src/handson/assets/handson-halo.gif', 'handson/assets')]

a = Analysis(
    ['src/handson/__main__.py'],
    pathex=['src'],
    binaries=[],
    datas=datas,
    hiddenimports=[
        'rapidocr_onnxruntime',
        'onnxruntime',
        'cv2',
        'numpy',
        'pyautogui',
        'pygetwindow',
        'pyperclip',
        'mcp.server.lowlevel',
        'mcp.server.stdio',
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='handson',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

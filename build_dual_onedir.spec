# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

common_hiddenimports = []
for package in ("fitz", "pytesseract", "PIL", "cv2", "numpy", "openpyxl"):
    common_hiddenimports += collect_submodules(package)

common_excludes = [
    "PySide2", "PySide6", "PyQt5", "PyQt6",
    "torch", "tensorflow", "pandas", "sklearn", "scipy",
    "matplotlib", "seaborn", "notebook", "jupyter", "IPython",
    "sympy", "django", "flask", "sqlalchemy",
    "pytest", "mypy", "numba", "llvmlite", "mkl",
    "setuptools", "wheel", "pip",
    "tkinter.test", "unittest", "test", "tests",
    "numpy.tests", "PIL.tests", "openpyxl.tests",
]

a_gui = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=common_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=common_excludes,
    noarchive=False,
)
pyz_gui = PYZ(a_gui.pure)
exe_gui = EXE(
    pyz_gui,
    a_gui.scripts,
    [],
    exclude_binaries=True,
    name="扫描件智能纠偏工具",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
)

a_cli = Analysis(
    ["cli.py"],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=common_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=common_excludes,
    noarchive=False,
)
pyz_cli = PYZ(a_cli.pure)
exe_cli = EXE(
    pyz_cli,
    a_cli.scripts,
    [],
    exclude_binaries=True,
    name="扫描件智能纠偏工具-cli",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe_gui,
    exe_cli,
    a_gui.binaries,
    a_gui.datas,
    a_cli.binaries,
    a_cli.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="扫描件智能纠偏工具",
)

# -*- mode: python ; coding: utf-8 -*-
# Windows and Linux single-file builds.
import sys
from pathlib import Path

runtime_sources = [
    (str(path), str(path.parent))
    for pattern in ("*.py", "组件/*.py") for path in Path("qtefun").glob(pattern)
]
if not Path("qtefun/组件/主窗口.py").is_file():
    raise FileNotFoundError("Initialize the qtefun submodule before packaging")

a = Analysis(
    ["QtEasyDesigner.py"],
    datas=[*runtime_sources, ("designer/ui/logo.svg", "designer/ui")],
    hiddenimports=["sqlite3", "csv", "decimal", "calendar", "statistics", "json"],
    excludes=["pytest", "tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="QtEasyDesigner",
    console=sys.platform != "win32",
    icon="icon.ico" if sys.platform == "win32" else None,
    upx=False,
)

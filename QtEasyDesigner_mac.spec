# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path

runtime_sources = [
    (str(path), str(path.parent))
    for pattern in ("*.py", "组件/*.py") for path in Path("qtefun").glob(pattern)
]
if not Path("qtefun/组件/主窗口.py").is_file():
    raise FileNotFoundError("Initialize the qtefun submodule before packaging")

a = Analysis(
    ["QtEasyDesigner.py"],
    datas=runtime_sources,
    excludes=["pytest", "tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="QtEasyDesigner",
    console=False,
    upx=False,
    target_arch=os.environ.get("QT_MACOS_ARCH") or None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="QtEasyDesigner", upx=False)
app = BUNDLE(
    coll,
    name="QtEasyDesigner.app",
    icon="QtEasyDesigner.icns",
    bundle_identifier="io.github.duolabmeng6.QtEasyDesigner",
)

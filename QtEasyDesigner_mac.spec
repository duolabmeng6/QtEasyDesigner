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
    datas=[*runtime_sources, ("designer/ui/logo.svg", "designer/ui")],
    hiddenimports=["sqlite3", "csv", "decimal", "calendar", "statistics", "json"],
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
    info_plist={
        "CFBundleDisplayName": "QtEasyDesigner",
        "CFBundleShortVersionString": "2.0.0",
        "CFBundleVersion": "2.0.0a3",
        "NSDesktopFolderUsageDescription": "打开和保存您选择的桌面窗口工程及其 Python 文件。",
        "NSDocumentsFolderUsageDescription": "读取和保存您选择的文稿目录中的窗口工程。",
        "NSDownloadsFolderUsageDescription": "打开和保存您选择的下载目录中的窗口工程。",
        "NSNetworkVolumesUsageDescription": "读取和保存您选择的网络共享目录中的窗口工程。",
        "NSRemovableVolumesUsageDescription": "读取和保存您选择的外接存储设备中的窗口工程。",
    },
)

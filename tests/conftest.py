import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "qt_esay_model" / "测试代码生成的目录"


@pytest.fixture
def legacy(tmp_path):
    directory = tmp_path / "旧项目 副本"
    directory.mkdir()
    for name in ("启动窗口.json", "ui_启动窗口.py", "app_启动窗口.py"):
        (directory / name).write_bytes((SAMPLE / name).read_bytes())
    return directory / "启动窗口.json"

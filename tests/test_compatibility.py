"""Test actual project files, never importing a user's project into the designer."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_example(directory, title):
    script = f"""
import app_启动窗口
from PySide6.QtWidgets import QApplication
app = QApplication([])
window = app_启动窗口.MainWin()
assert window.ui.按钮1.text() == {title!r}
window.ui.按钮1.click()
window.ui.按钮2.click()
window.ui.按钮5.click()
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=directory,
        text=True,
        check=False,
        capture_output=True,
        timeout=20,
        env={**os.environ, "PYTHONPATH": str(ROOT), "PYTHONUTF8": "1"},
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def test_original_sample(legacy):
    lines = run_example(legacy.parent, "按钮1")
    assert lines.count("按钮1被点击") == 2
    assert lines.count("按钮5被点击") == 1

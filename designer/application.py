import argparse
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QLibraryInfo, QLocale, QSettings, QTranslator
from PySide6.QtWidgets import QApplication

from designer.project.storage import Project
from designer.runtime.python_env import default_python
from designer.ui.icons import icon
from designer.ui.main_window import MainWindow


def arguments(argv):
    parser = argparse.ArgumentParser(description="QtEasyDesigner 可视化窗口设计器")
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--port", type=int)
    parser.add_argument("--blank", action="store_true")
    values = []
    for arg in argv:
        if arg.startswith("文件路径="):
            values.append(arg.removeprefix("文件路径="))
        elif arg.startswith("port="):
            values.append("--port=" + arg.removeprefix("port="))
        else:
            values.append(arg)
    options = parser.parse_intermixed_args(values)
    if options.port is not None and not 0 <= options.port <= 65535:
        parser.error("端口应在 0 到 65535 之间")
    return options


def run(argv):
    smoke = argv == ["test"]
    options = arguments([] if smoke else argv)
    app = QApplication([sys.argv[0]])
    app.setApplicationName("QtEasyDesigner")
    app.setWindowIcon(icon("logo"))
    translator = QTranslator(app)
    if translator.load(
        QLocale("zh_CN"), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    ):
        app.installTranslator(translator)
    if smoke:
        return smoke_test(app)
    window = MainWindow(options.paths, options.port, starter=not options.blank)
    window.show()
    return app.exec()


PROBE = """import csv, decimal, sqlite3
from app_登录窗口 import QApplication, MainWin
app = QApplication([])
window = MainWin()
window.show()
app.processEvents()
window.ui.账号编辑框.setText('运行自检')
assert window.ui.账号编辑框.text() == '运行自检'
window.ui.登录按钮.click()
window.close()
with sqlite3.connect(':memory:') as db:
    assert db.execute('SELECT 1').fetchone() == (1,)
print('窗口启动成功', flush=True)
"""


def check_process(window, executable, entry):
    """Smoke tests alone can block the GUI while the child is running."""
    window.console.clear()
    runner = window.runner
    runner.start(executable, entry)
    if runner.check.active:
        runner.check.process.waitForFinished(20000)
    process = runner.process
    ok = (
        process.waitForFinished(35000)
        and not process.exitCode()
        and runner.selected == executable
        and "窗口启动成功" in window.console.toPlainText()
    )
    if not ok:
        runner.stop()
        print(window.console.toPlainText(), file=sys.stderr)
    return ok


def smoke_test(app):
    """Verify a packaged designer can actually launch the project it generated."""
    with TemporaryDirectory(prefix="qted-test-") as folder:
        root = Path(folder) / "同步盘 体验"
        root.mkdir()
        settings = QSettings(str(root / "settings.ini"), QSettings.Format.IniFormat)
        window = MainWindow(settings=settings)
        window.show()
        app.processEvents()
        path = root / "登录窗口.json"
        if not window.isVisible() or not window.canvas.widgets or not window.save_to(path):
            return 1
        project, doc = Project.open(path)
        if (
            not project.app.is_file()
            or doc != window.session.doc
            or not (root / "qtefun/组件/主窗口.py").is_file()
        ):
            return 1
        # Reproduce the old setting that mistakenly stored the design file as Python.
        settings.setValue(window.python_key(), str(path))
        check = root / "app_启动自检.py"
        check.write_text(PROBE, encoding="utf-8")
        if window.executable() != default_python() or not check_process(
            window, window.executable(), check
        ):
            return 2
        external = os.environ.get("QTED_TEST_PYTHON")
        if external and not check_process(window, external, check):
            return 3
        window.close()
        print("app run success")
        return 0

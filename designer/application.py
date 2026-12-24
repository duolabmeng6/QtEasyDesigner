import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QLibraryInfo, QLocale, QSettings, QTranslator
from PySide6.QtWidgets import QApplication

from designer.project.storage import Project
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


def smoke_test(app):
    """Exercise the real window, serializer and bundled qtefun without touching user files."""
    with TemporaryDirectory(prefix="qted-test-") as folder:
        root = Path(folder)
        settings = QSettings(str(root / "settings.ini"), QSettings.Format.IniFormat)
        window = MainWindow(settings=settings)
        window.show()
        app.processEvents()
        path = root / "登录窗口.json"
        if not window.isVisible() or not window.canvas.widgets or not window.save_to(path):
            return 1
        project, doc = Project.open(path)
        if (
            project.app.is_file()
            and doc == window.session.doc
            and (root / "qtefun/组件/主窗口.py").is_file()
        ):
            window.close()
            print("app run success")
            return 0
        return 1

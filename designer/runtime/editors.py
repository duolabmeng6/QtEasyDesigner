"""Editor launchers use argument arrays, never a shell command assembled from a filename."""

import os
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QUrl, QUrlQuery, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkReply, QNetworkRequest

from designer.core.document import DesignError
from designer.runtime.processes import child_environment, external_libraries

PYCHARM = "PyCharm"
VSCODE = "VS Code"


def launcher(kind, path):
    text = str(path).strip().strip('"')
    if not text:
        return ""
    file = Path(os.path.expanduser(os.path.expandvars(text)))
    if file.suffix.lower() == ".app":
        if kind == VSCODE:
            file /= "Contents/Resources/app/bin/code"
        else:
            file /= "Contents/MacOS/pycharm"
    if file.suffix.lower() in (".cmd", ".bat"):
        if kind != VSCODE or file.stem.lower() not in ("code", "code-insiders"):
            return ""
        # VS Code on Windows puts its command script in bin/. Use the native binary.
        file = file.parent.parent / (
            "Code.exe" if file.stem.lower() == "code" else "Code - Insiders.exe"
        )
    if not file.is_absolute():
        if file.name != str(file):
            return ""
        found = shutil.which(str(file))
        return launcher(kind, found) if found and Path(found).is_absolute() else ""
    return str(file)


def editor_paths(kind):
    if sys.platform == "darwin":
        for base in (Path("/Applications"), Path.home() / "Applications"):
            if kind == VSCODE:
                yield base / "Visual Studio Code.app"
            else:
                yield base / "PyCharm.app"
                yield base / "PyCharm CE.app"
    if sys.platform == "win32":
        for variable in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
            if not os.environ.get(variable):
                continue
            base = Path(os.environ[variable])
            if variable == "LOCALAPPDATA":
                base /= "Programs"
            if kind == VSCODE:
                yield base / "Microsoft VS Code/Code.exe"
            else:
                yield from sorted(base.glob("JetBrains/PyCharm*/bin/pycharm64.exe"), reverse=True)
    for name in (
        ("code", "code-insiders", "codium")
        if kind == VSCODE
        else ("pycharm", "charm", "pycharm64", "pycharm-community")
    ):
        if path := shutil.which(name):
            yield Path(path)


def find_editor(kind):
    for item in editor_paths(kind):
        result = launcher(kind, item)
        if result and Path(result).is_file() and os.access(result, os.X_OK):
            return result
    return ""


def launch_detached(command, args):
    if not getattr(sys, "frozen", False):
        return QProcess.startDetached(command, args)[0]
    process = QProcess()
    process.setProgram(command)
    process.setArguments(args)
    process.setProcessEnvironment(child_environment())
    with external_libraries():
        return process.startDetached()[0]


class Editor(QObject):
    status = Signal(str)
    fallback = Signal(str, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.network.finished.connect(self.completed)
        self.network.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))

    def open(self, project, handler="", *, port=0, command="", kind=PYCHARM):
        path = project.app
        if not path.is_file():
            raise DesignError(f"入口文件不存在：{path}")
        line, offset = project.application().location(handler) if handler else (1, 0)
        if kind not in (VSCODE, PYCHARM):
            raise DesignError("请选择 VS Code 或 PyCharm。")
        if kind == VSCODE or not port:
            self.external(path, line, command, kind)
            return
        if not 1 <= port <= 65535:
            raise DesignError("插件端口必须为 1 至 65535。")
        url = QUrl(f"http://127.0.0.1:{port}/myserver")
        query = QUrlQuery()
        query.addQueryItem("type", "target")
        query.addQueryItem("file", path.name)
        query.addQueryItem("def", str(offset))
        url.setQuery(query)
        request = QNetworkRequest(url)
        request.setTransferTimeout(1500)
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.ManualRedirectPolicy,
        )
        reply = self.network.get(request)
        reply.setProperty("filePath", str(path))
        reply.setProperty("lineNumber", line)
        reply.setProperty("command", command)

    def completed(self, reply):
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        path = Path(reply.property("filePath"))
        line = reply.property("lineNumber")
        if reply.error() == QNetworkReply.NetworkError.NoError and status and 200 <= status < 300:
            self.status.emit(f"已通知 PyCharm 打开 {path.name} 第 {line} 行")
        else:
            self.external(path, line, reply.property("command"))
        reply.deleteLater()

    def external(self, path, line, command, kind=PYCHARM, *, prompt=True):
        executable = launcher(kind, command) if command else find_editor(kind)
        args = ["--goto", f"{path}:{line}:1"] if kind == VSCODE else ["--line", str(line), str(path)]
        if executable and launch_detached(executable, args):
            self.status.emit(f"已请求 {kind} 打开 {path.name} 第 {line} 行")
            return True
        if prompt:
            self.fallback.emit(str(path), line)
        return False

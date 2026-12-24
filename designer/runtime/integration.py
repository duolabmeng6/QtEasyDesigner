"""Project execution and the existing QtEasyDesigner JetBrains plugin protocol."""

import codecs
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QUrl, QUrlQuery, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkReply, QNetworkRequest

from designer.core.document import DesignError


def interpreter(directory, configured=""):
    if configured:
        return configured
    for folder in (".venv", "venv", "env"):
        for executable in ("bin/python", "Scripts/python.exe"):
            path = directory / folder / executable
            if path.is_file():
                return str(path)
    return "" if getattr(sys, "frozen", False) else sys.executable


class Runner(QObject):
    output = Signal(str)
    running = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.failure)
        self.last_output = ""
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.stopping = False

    @property
    def active(self):
        return self.process.state() != QProcess.ProcessState.NotRunning

    def start(self, executable, entry):
        if self.active:
            raise DesignError("请先停止正在运行的程序。")
        if not executable or not Path(executable).is_file():
            raise DesignError("找不到 Python，请在「设置 → 项目解释器」中选择可用的解释器。")
        if not entry.is_file():
            raise DesignError(f"找不到入口文件：{entry}")
        self.decoder.reset()
        self.last_output = ""
        self.stopping = False
        self.process.setWorkingDirectory(str(entry.parent))
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        # A PyInstaller parent may have redirected shared-library search paths.
        if getattr(sys, "frozen", False):
            for key in ("LD_LIBRARY_PATH", "LIBPATH"):
                if env.contains(key + "_ORIG"):
                    env.insert(key, env.value(key + "_ORIG"))
                else:
                    env.remove(key)
            for key in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH"):
                env.remove(key)
        self.process.setProcessEnvironment(env)
        self.output.emit(f"▶ {executable}  {entry}\n")
        self.running.emit(True)
        self.process.start(executable, ["-u", str(entry)])

    def read(self):
        text = self.decoder.decode(bytes(self.process.readAllStandardOutput()))
        if text:
            self.last_output = (self.last_output + text)[-2000:]
            self.output.emit(text)

    def finished(self, code, status):
        self.read()
        tail = self.decoder.decode(b"", final=True)
        if tail:
            self.output.emit(tail)
        if code and not self.stopping and "ModuleNotFoundError:" in self.last_output:
            if "No module named 'PySide6" in self.last_output:
                self.output.emit(
                    "所选 Python 缺少 PySide6。请切换项目解释器，或在该环境安装 PySide6。\n"
                )
            elif "No module named 'qtefun" in self.last_output:
                self.output.emit("请检查项目目录下的 qtefun 组件库是否完整。\n")
        self.output.emit(
            "\n程序已停止。\n" if self.stopping else f"\n进程已结束，退出代码 {code}。\n"
        )
        self.running.emit(False)

    def failure(self, error):
        if not self.stopping:
            self.output.emit(f"运行错误：{self.process.errorString()}\n请检查项目解释器和依赖。\n")
        if error == QProcess.ProcessError.FailedToStart:
            self.running.emit(False)

    def stop(self):
        if self.active:
            self.stopping = True
            self.process.terminate()
            if not self.process.waitForFinished(800):
                self.process.kill()
                self.process.waitForFinished(1000)


class Editor(QObject):
    status = Signal(str)
    fallback = Signal(str, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.network.finished.connect(self.completed)
        self.network.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))

    def open(self, project, handler="", *, port=0, command=""):
        path = project.app
        if not path.is_file():
            raise DesignError(f"入口文件不存在：{path}")
        line, offset = project.application().location(handler) if handler else (1, 0)
        if not port:
            self.external(path, line, command)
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

    def external(self, path, line, command):
        if command:
            ok, _ = QProcess.startDetached(command, ["--line", str(line), str(path)])
            if ok:
                self.status.emit(f"已请求 PyCharm 打开 {path.name} 第 {line} 行")
                return
        self.fallback.emit(str(path), line)

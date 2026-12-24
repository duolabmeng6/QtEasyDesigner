"""Check the environment before starting trusted code in a separate process."""

import codecs
import sys

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

from designer.core.document import DesignError
from designer.runtime.editors import Editor
from designer.runtime.processes import child_environment, external_libraries
from designer.runtime.python_env import (
    BUILTIN,
    EnvironmentTask,
    default_python,
    display_name,
    interpreter,
    python_issue,
)

__all__ = ["Editor", "Runner", "interpreter"]


def permission_tip():
    if sys.platform == "darwin":
        return (
            "可在「设置 → 项目文件夹权限」重新选择目录，或检查系统的「隐私与安全性 → 文件与文件夹」。"
        )
    return ""


class Runner(QObject):
    output = Signal(str)
    running = Signal(bool)
    environment_error = Signal()
    recovered = Signal(object, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.failure)
        self.check = EnvironmentTask(self)
        self.check.finished.connect(self.checked)
        self.retry = QTimer(self)
        self.retry.setSingleShot(True)
        self.retry.timeout.connect(lambda: self.check.check(self.selected))
        self.last_output = ""
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.stopping = False
        self.entry = None
        self.embedded = False

    @property
    def active(self):
        return (
            self.retry.isActive()
            or self.check.active
            or self.process.state() != QProcess.ProcessState.NotRunning
        )

    def start(self, executable, entry):
        if self.active:
            raise DesignError("请先停止正在运行的程序。")
        if issue := python_issue(executable):
            raise DesignError(issue)
        if not entry.is_file():
            raise DesignError(f"找不到入口文件：{entry}")
        self.decoder.reset()
        self.last_output = ""
        self.stopping = False
        self.entry = entry.absolute()
        self.selected = executable
        self.embedded = executable == BUILTIN
        self.output.emit(f"▶ {display_name(executable)}  {self.entry}\n")
        self.running.emit(True)
        self.check.check(executable)

    def recover(self, reason):
        # Only a failed probe or a failure to exec is retryable. Never replay user code.
        fallback = default_python()
        if self.stopping or self.selected == fallback or python_issue(fallback):
            return False
        self.selected = fallback
        self.embedded = fallback == BUILTIN
        self.output.emit(f"{reason}\n已自动切换到 {display_name(fallback)}。\n")
        # Qt still cleans up its pipes after emitting FailedToStart. Starting the
        # same QProcess inside that signal can discard the second child's output.
        self.retry.start(0)
        self.recovered.emit(self.entry, fallback)
        return True

    def checked(self, info):
        if self.stopping:
            self.output.emit("\n程序已停止。\n")
            self.running.emit(False)
            return
        if info.error:
            if self.recover(info.error):
                return
            self.output.emit(f"环境检测未通过。{info.error}\n请点击「修复环境」。\n")
            self.running.emit(False)
            self.environment_error.emit()
            return
        self.process.setWorkingDirectory(str(self.entry.parent))
        self.process.setProcessEnvironment(child_environment(embedded=self.embedded))
        if self.embedded:
            self.process.start(sys.executable, ["--run-project", str(self.entry)])
        else:
            with external_libraries():
                self.process.start(info.executable, ["-u", str(self.entry)])

    def read(self):
        text = self.decoder.decode(bytes(self.process.readAllStandardOutput()))
        if text:
            self.last_output = (self.last_output + text)[-2400:]
            self.output.emit(text)

    def finished(self, code, status):
        self.read()
        tail = self.decoder.decode(b"", final=True)
        if tail:
            self.output.emit(tail)
        if code and not self.stopping:
            if "No module named 'PySide6" in self.last_output:
                self.output.emit("所选 Python 缺少 PySide6，请点击「修复环境」。\n")
                self.environment_error.emit()
            elif "No module named 'qtefun" in self.last_output:
                self.output.emit("请检查项目目录下的 qtefun 组件库是否完整。\n")
            elif "ModuleNotFoundError:" in self.last_output:
                self.output.emit("项目需要额外的库，请在「Python 环境」选择装有该库的解释器。\n")
                self.environment_error.emit()
            elif (
                "PermissionError:" in self.last_output
                or "Operation not permitted" in self.last_output
            ):
                self.output.emit("请检查工程目录的访问权限。" + permission_tip() + "\n")
        self.output.emit(
            "\n程序已停止。\n" if self.stopping else f"\n进程已结束，退出代码 {code}。\n"
        )
        self.running.emit(False)

    def failure(self, error):
        if not self.stopping:
            detail = self.process.errorString()
            if error == QProcess.ProcessError.FailedToStart and self.recover(
                f"解释器启动失败。{detail}"
            ):
                return
            self.output.emit(f"运行错误：{detail}\n")
            if error == QProcess.ProcessError.FailedToStart:
                self.output.emit(
                    "请检查 Python 是否可执行，以及工程目录是否允许访问。" + permission_tip() + "\n"
                )
                self.environment_error.emit()
        if error == QProcess.ProcessError.FailedToStart:
            self.running.emit(False)

    def stop(self):
        if self.active:
            self.stopping = True
            if self.retry.isActive():
                self.retry.stop()
                self.output.emit("\n程序已停止。\n")
                self.running.emit(False)
                return
            if self.check.active:
                self.check.cancel()
                return
            self.process.terminate()
            if not self.process.waitForFinished(800):
                self.process.kill()
                self.process.waitForFinished(1000)

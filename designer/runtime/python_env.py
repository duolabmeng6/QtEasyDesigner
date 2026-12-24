"""Discover Python without executing project files. Only explicit checks start a process."""

import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PySide6 import __version__ as QT_VERSION
from PySide6.QtCore import QObject, QProcess, QStandardPaths, QTimer, Signal

from designer.core.document import DesignError
from designer.runtime.processes import child_environment, external_libraries

BUILTIN = ":builtin:"
PACKAGE = "PySide6-Essentials==6.12.1"
PYTHON_NAME = re.compile(r"(?:pythonw?|pypy|py)(?:\d+(?:\.\d+)*)?[tm]?(?:\.exe)?", re.IGNORECASE)
CHECK = """
import sys, json
sys.path = [p for p in sys.path if p]
result = dict(python=sys.version.split()[0], qt='', error='')
try:
    import PySide6
    from PySide6 import QtCore, QtWidgets, QtGui, QtNetwork, QtSvg
    result['qt'] = PySide6.__version__
except Exception as exc:
    result['error'] = type(exc).__name__ + ': ' + str(exc)
print('QTED_PYTHON=' + json.dumps(result, ensure_ascii=True))
"""


def bundled():
    return bool(getattr(sys, "frozen", False))


def default_python():
    return BUILTIN if bundled() else sys.executable


def display_name(executable):
    if executable == BUILTIN:
        return "内置 Python " + sys.version.split()[0]
    return executable


def venv_python(folder):
    return folder / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def normalize(text):
    """Retain venv symlinks. Resolving bin/python would silently leave its environment."""
    text = str(text).strip().strip('"')
    if not text or text == BUILTIN:
        return text
    path = Path(os.path.expanduser(os.path.expandvars(text)))
    if not path.is_absolute():
        return str(path)
    if path.is_dir():
        for item in (
            venv_python(path),
            path / "python.exe",
            path / "bin/python3",
            path / "python3",
            path / "python",
        ):
            if item.is_file():
                return str(item)
    return str(path)


def python_issue(executable):
    if executable == BUILTIN:
        return "" if bundled() else "当前从源码启动，请改用当前 Python。"
    path = Path(executable)
    if not executable or not path.is_absolute():
        return "找不到 Python，请选择 Python 可执行文件的完整路径。"
    if path.suffix.lower() in (".json", ".py", ".pyw", ".ui"):
        return f"「{path.name}」是工程文件。请选择 python3 或 python.exe，也可以使用推荐环境。"
    if not path.is_file():
        return f"找不到 Python 可执行文件，请检查路径。\n{path}"
    if not PYTHON_NAME.fullmatch(path.name):
        return f"「{path.name}」不是 Python 启动器。请选择 python3 或 python.exe。"
    if not os.access(path, os.X_OK):
        return f"所选 Python 没有执行权限，请换用可执行的解释器。\n{path}"
    if sys.platform == "win32" and "windowsapps" in {p.lower() for p in path.parts}:
        try:
            if not path.stat().st_size:
                return "这是 Windows 应用执行别名。请选择已安装的 Python。"
        except OSError:
            return "无法读取 Python，请重新选择解释器。"
    return ""


def interpreter(directory, configured=""):
    if configured:
        return default_python() if python_issue(configured) else configured
    for folder in (".venv", "venv", "env"):
        for relative in ("bin/python", "bin/python3", "Scripts/python.exe"):
            path = directory / folder / relative
            if path.is_file() and not python_issue(str(path)):
                return str(path)
    return default_python()


def _installations():
    home = Path.home()
    for name in ("python3", "python", "python3.15", "python3.14", "python3.13", "python3.12"):
        if found := shutil.which(name):
            yield Path(found)
    if sys.platform == "win32":
        import winreg

        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for minor in range(15, 9, -1):
                key = rf"SOFTWARE\Python\PythonCore\3.{minor}\InstallPath"
                try:
                    with winreg.OpenKey(root, key) as handle:
                        yield Path(winreg.QueryValue(handle, None)) / "python.exe"
                except OSError:
                    pass
        directory = Path(os.environ.get("LOCALAPPDATA", home)) / "Programs/Python"
        yield from sorted(directory.glob("Python3*/python.exe"), reverse=True)
    else:
        for folder in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", home / ".local/bin"):
            yield Path(folder) / "python3"
        for prefix in (
            Path("/Library/Frameworks/Python.framework/Versions"),
            home / ".pyenv/versions",
        ):
            yield from sorted(prefix.glob("3.*/bin/python3"), reverse=True)
    uv_dir = Path(os.environ.get("UV_PYTHON_INSTALL_DIR", home / ".local/share/uv/python"))
    for item in sorted(uv_dir.glob("cpython-3.*"), reverse=True):
        yield item / ("python.exe" if sys.platform == "win32" else "bin/python3")


def candidates(directory):
    """Listing paths is safe on project open. Never probe a local .venv without consent."""
    seen = set()
    for path in (interpreter(directory), default_python(), *map(str, _installations())):
        if path in seen or python_issue(path):
            continue
        if sys.platform == "darwin" and path == "/usr/bin/python3":
            # Apple's placeholder can display an unrelated Xcode installation prompt.
            continue
        seen.add(path)
        yield path


def find_uv():
    if found := shutil.which("uv"):
        return found
    for prefix in (Path.home() / ".local/bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")):
        candidate = prefix / ("uv.exe" if sys.platform == "win32" else "uv")
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return ""


def environment_root(directory):
    storage = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    if not storage:
        raise DesignError("没有可用的应用数据目录，请手动选择 Python。")
    key = hashlib.sha256(os.fsencode(os.path.normcase(directory.absolute()))).hexdigest()[:16]
    return Path(storage) / "environments" / key


@dataclass(frozen=True)
class PythonInfo:
    executable: str
    version: str = ""
    qt: str = ""
    error: str = ""

    @property
    def summary(self):
        return self.error or f"Python {self.version}  ·  PySide6 {self.qt}"


def check_output(executable, text):
    for line in reversed(text.splitlines()):
        if not line.startswith("QTED_PYTHON="):
            continue
        try:
            result = json.loads(line.removeprefix("QTED_PYTHON="))
            version, qt, detail = result["python"], result["qt"], result["error"]
            if not all(isinstance(s, str) for s in (version, qt, detail)):
                break
            if not version.startswith("3.") or int(version.split(".")[1]) < 10:
                return PythonInfo(
                    executable, version, error="需要 Python 3.10 或更高版本，推荐 Python 3.15。"
                )
            if not qt or detail:
                return PythonInfo(
                    executable,
                    version,
                    error=f"Python {version} 无法加载 PySide6。可一键修复或更换解释器。\n{detail[:360]}",
                )
            return PythonInfo(executable, version, qt)
        except (ValueError, KeyError, TypeError, IndexError):
            break
    return PythonInfo(executable, error="未识别到有效的 Python，请选择 python3 或 python.exe。")


class EnvironmentTask(QObject):
    """Qt's process loop keeps probes, venv creation and pip cancellable."""

    finished = Signal(object)
    progress = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read)
        self.process.finished.connect(self.completed)
        self.process.errorOccurred.connect(self.failed)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.timeout)
        self.active = False
        self.created = None
        self.steps = []

    def check(self, executable):
        if self.active:
            raise DesignError("环境检测正在进行。")
        self.executable = executable
        if issue := python_issue(executable):
            self.finished.emit(PythonInfo(executable, error=issue))
        elif executable == BUILTIN or executable == sys.executable:
            self.finished.emit(PythonInfo(executable, sys.version.split()[0], QT_VERSION))
        else:
            self.steps = []
            self._start()

    def repair(self, root, base="", uv=""):
        if self.active:
            raise DesignError("环境检测正在进行。")
        if not base and not uv:
            raise DesignError("没有找到外部 Python 或 uv。可以使用推荐环境，或先安装 Python。")
        if base and (base == BUILTIN or python_issue(base)):
            raise DesignError("请选择可用于创建独立环境的外部 Python。")
        root.mkdir(parents=True, exist_ok=True)
        self.created = Path(tempfile.mkdtemp(prefix="env-", dir=root))
        self.executable = str(venv_python(self.created))
        if base:
            create = [base, "-I", "-m", "venv", str(self.created)]
            install = [
                self.executable,
                "-I",
                "-m",
                "pip",
                "--isolated",
                "--require-virtualenv",
                "--disable-pip-version-check",
                "install",
                "--only-binary=:all:",
                "--no-input",
                PACKAGE,
            ]
        else:
            create = [
                uv,
                "venv",
                "--no-project",
                "--managed-python",
                "--python",
                "3.15",
                str(self.created),
            ]
            install = [
                uv,
                "pip",
                "install",
                "--python",
                self.executable,
                "--only-binary",
                ":all:",
                PACKAGE,
            ]
        self.steps = [
            ("正在创建独立 Python 环境…", create, 180),
            ("正在安装 PySide6 及其依赖…", install, 360),
        ]
        self._start()

    def _start(self):
        self.active = True
        self.steps.append(("正在检测 Python 和 PySide6…", [self.executable, "-c", CHECK], 15))
        self._next()

    def _next(self):
        message, command, seconds = self.steps.pop(0)
        self.progress.emit(message)
        self.buffer = ""
        self.aborted = ""
        env = child_environment()
        for key in ("PIP_TARGET", "PIP_PREFIX", "PIP_USER", "UV_TARGET", "UV_PREFIX"):
            env.remove(key)
        self.process.setProcessEnvironment(env)
        self.process.setWorkingDirectory(str(self.created or Path.home()))
        self.timer.start(seconds * 1000)
        with external_libraries():
            self.process.start(command[0], command[1:])

    def read(self):
        chunk = bytes(self.process.readAllStandardOutput()).decode("utf-8", "replace")
        self.buffer = (self.buffer + chunk)[-8192:]

    def failed(self, error):
        if self.active and error == QProcess.ProcessError.FailedToStart:
            self._finish(
                PythonInfo(
                    self.executable,
                    error=f"无法启动 Python 或安装工具。\n{self.process.errorString()}",
                )
            )

    def completed(self, code, status):
        if not self.active:
            return
        self.timer.stop()
        self.read()
        if self.aborted:
            self._finish(PythonInfo(self.executable, error=self.aborted))
        elif code != 0 or status != QProcess.ExitStatus.NormalExit:
            message = (
                "创建独立环境失败，请检查 Python、磁盘空间和网络。"
                if self.created
                else "所选 Python 检测失败，请换用推荐环境或其他解释器。"
            )
            self._finish(
                PythonInfo(self.executable, error=message + "\n" + self.buffer.strip()[-500:])
            )
        elif self.steps:
            self._next()
        else:
            self._finish(check_output(self.executable, self.buffer))

    def _finish(self, result):
        self.timer.stop()
        self.active = False
        if self.created and result.error:
            # Only a new, private directory from this operation is eligible for cleanup.
            shutil.rmtree(self.created, ignore_errors=True)
        self.created = None
        self.steps = []
        self.finished.emit(result)

    def timeout(self):
        self.cancel("环境操作超时，请检查解释器和网络，或改用推荐环境。")

    def cancel(self, message="已取消环境操作。"):
        if self.active:
            self.aborted = message
            self.process.kill()
            self.process.waitForFinished(1500)

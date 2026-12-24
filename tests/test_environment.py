import os
import subprocess
import sys

import pytest
from PySide6.QtCore import QProcess, QSettings, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialogButtonBox,
    QLineEdit,
    QMessageBox,
)

from designer.core.document import DesignError
from designer.project.storage import Project
from designer.runtime.editors import VSCODE, Editor, launcher
from designer.runtime.integration import Runner
from designer.runtime.python_env import (
    BUILTIN,
    EnvironmentTask,
    check_output,
    default_python,
    interpreter,
    normalize,
    python_issue,
    venv_python,
)
from designer.ui.main_window import MainWindow
from designer.ui.python_dialog import PythonDialog


@pytest.fixture
def workbench(tmp_path, monkeypatch, qtbot):
    w = MainWindow(settings=QSettings(str(tmp_path / "prefs.ini"), QSettings.Format.IniFormat))
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    yield w
    w.runner.stop()
    w.session.history.setClean()


def test_bad_saved_path_recovers_and_runs_once(workbench, tmp_path, qtbot):
    w = workbench
    folder = tmp_path / "桌面 同步盘"
    folder.mkdir()
    design = folder / "登录窗口.json"
    project = Project.plan(w.session.doc, design).commit()
    source = project.app.read_text(encoding="utf-8")
    project.app.write_text(
        "from pathlib import Path\nwith Path('count').open('a') as f: f.write('1')\n"
        "print('已经运行')\nraise SystemExit(0)\n" + source,
        encoding="utf-8",
    )
    w.open_path(design)
    w.settings.setValue(w.python_key(), str(design))
    assert "工程文件" in python_issue(str(design))
    with pytest.raises(DesignError, match="工程文件"):
        w.runner.start(str(design), project.app)
    assert w.executable() == default_python()
    with qtbot.waitSignal(w.runner.running, check_params_cb=lambda flag: not flag, timeout=10000):
        w.run()
    log = w.console.toPlainText()
    assert "已自动切换" in log and "已经运行" in log and "execve" not in log
    assert w.configured_python() == default_python()
    assert (folder / "count").read_text() == "1"
    assert not any(line.startswith(f"▶ {design}") for line in log.splitlines())


def test_unsaved_run_never_needs_a_file_dialog(workbench, qtbot, monkeypatch):
    w = workbench
    w.session.set_property("标题", "试运行")
    monkeypatch.setattr(w, "save_as", lambda: pytest.fail("Save As"))
    w.run()
    entry = w.runner.entry
    try:
        qtbot.waitUntil(lambda: w.runner.process.state() == QProcess.ProcessState.Running)
        assert entry.is_file()
        assert "试运行" in (entry.parent / "ui_登录窗口.py").read_text(encoding="utf-8")
        assert w.page.project is None and not w.session.history.isClean()
    finally:
        w.runner.stop()
    assert not entry.parent.exists()


def test_unusable_env_preflight_then_business_error_does_not_repeat(tmp_path, qtbot):
    # A genuine venv without PySide6 must not get as far as running the script.
    env = tmp_path / ".venv"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(env)], check=True)
    path = str(venv_python(env))
    assert normalize(str(env)) == path
    assert interpreter(tmp_path) == path
    entry = tmp_path / "app_小账本.py"
    entry.write_text(
        "from pathlib import Path\nwith Path('count').open('a') as f: f.write('1')\n"
        "import no_such_ledger_package\n",
        encoding="utf-8",
    )
    runner = Runner()
    events = []
    lines = []
    runner.recovered.connect(lambda entry, exe: events.append((entry, exe)))
    runner.output.connect(lines.append)
    with qtbot.waitSignal(runner.running, check_params_cb=lambda flag: not flag, timeout=15000):
        runner.start(path, entry)
    assert events == [(entry, default_python())]
    assert (tmp_path / "count").read_text() == "1"
    log = "".join(lines)
    assert "无法加载 PySide6" in log and "额外的库" in log
    assert not runner.active


def test_missing_and_old_python_diagnostics(tmp_path, monkeypatch):
    assert "找不到" in python_issue(str(tmp_path / "python"))
    assert "完整路径" in python_issue(normalize("relative/path"))
    assert python_issue(normalize("~qted_missing_user_123/python"))
    assert check_output("python", "not a Python").error
    for version in ("2.7", "3.9"):
        text = f'QTED_PYTHON={{"python":"{version}", "qt":"6.5", "error":""}}'
        assert "3.10" in check_output("python", text).error
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert interpreter(tmp_path, str(tmp_path / "app_入口.py")) == BUILTIN
    assert not python_issue(BUILTIN)


def test_dialog_rejects_form_and_preserves_settings_on_cancel(workbench, tmp_path, qtbot):
    w = workbench
    w.save_to(tmp_path / "测试.json")
    original = w.configured_python()
    dlg = PythonDialog(w)
    qtbot.addWidget(dlg)
    dlg.manual(str(w.page.project.path))
    assert not dlg.confirm.isEnabled() and "工程文件" in dlg.result.text()
    dlg.reject()
    assert w.configured_python() == original

    def use_recommended():
        dlg = w.findChildren(PythonDialog)[-1]
        dlg.choices.setCurrentIndex(0)
        dlg.confirm.click()

    QTimer.singleShot(0, use_recommended)
    assert w.configure_python() and w.configured_python() == default_python()


@pytest.mark.skipif(os.name == "nt", reason="executable POSIX test fixture")
def test_probe_timeout_cancel_and_failed_repair_keep_existing_files(tmp_path, qtbot):
    tool = tmp_path / "python3"
    tool.write_text("#!/bin/sh\nexec sleep 30\n")
    tool.chmod(0o700)
    task = EnvironmentTask()
    with qtbot.waitSignal(task.finished, timeout=4000) as result:
        task.check(str(tool))
        task.timer.start(50)
    assert "超时" in result.args[0].error
    assert not task.active
    live = tmp_path / "env-live"
    live.mkdir()
    with qtbot.waitSignal(task.finished, timeout=4000) as result:
        task.repair(tmp_path, base=str(tool))
        QTimer.singleShot(50, task.cancel)
    assert "取消" in result.args[0].error and list(tmp_path.glob("env-*")) == [live]
    tool.write_text("#!/bin/sh\nexit 3\n")
    with qtbot.waitSignal(task.finished, timeout=4000) as result:
        task.repair(tmp_path, base=str(tool))
    assert "创建独立环境失败" in result.args[0].error
    assert list(tmp_path.glob("env-*")) == [live]


def test_vscode_bypasses_plugin_and_preserves_goto_path(legacy, qtbot, monkeypatch):
    project, _ = Project.open(legacy)
    editor = Editor()
    code = legacy.parent / "Visual Studio Code.app"
    launcher_path = code / "Contents/Resources/app/bin/code"
    calls = []
    monkeypatch.setattr(
        "designer.runtime.editors.launch_detached", lambda path, args: not calls.append((path, args))
    )
    with qtbot.waitSignal(editor.status):
        editor.open(project, "按钮5被点击", port=9123, command=str(code), kind=VSCODE)
    line = project.application().location("按钮5被点击")[0]
    assert calls == [(str(launcher_path), ["--goto", f"{project.app}:{line}:1"])]
    assert launcher(VSCODE, legacy.parent / "bin/code.cmd") == str(legacy.parent / "Code.exe")
    assert launcher(VSCODE, legacy.parent / "other.bat") == ""


def test_select_vscode_and_jump_to_new_event(workbench, tmp_path, monkeypatch):
    w = workbench
    w.save_to(tmp_path / "主窗口.json")

    def configure():
        dialog = QApplication.activeModalWidget()
        dialog.findChild(QComboBox).setCurrentText(VSCODE)
        dialog.findChild(QLineEdit, "editorPath").setText(sys.executable)
        dialog.findChild(QDialogButtonBox).accepted.emit()

    QTimer.singleShot(0, configure)
    assert w.configure_editor()
    assert w.settings.value("editorKind") == VSCODE == w.actions_by_key["editor"].text()
    seen = []
    monkeypatch.setattr(
        "designer.runtime.editors.launch_detached", lambda path, args: not seen.append((path, args))
    )
    w.default_event()
    line = w.page.project.application().location("登录按钮被点击")[0]
    assert seen == [(sys.executable, ["--goto", f"{w.page.project.app}:{line}:1"])]


def test_folder_authorization_retries_only_io_once(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from designer.ui import dialogs

    monkeypatch.setattr(dialogs, "sys", SimpleNamespace(platform="darwin"))
    prompts = []
    attempts = []

    def access(owner, directory, error, *, write):
        prompts.append((directory, write))
        return True

    def once():
        attempts.append(1)
        if len(attempts) == 1:
            raise PermissionError("Operation not permitted")
        return "ok"

    monkeypatch.setattr(dialogs, "folder_access", access)
    assert dialogs.project_access(None, tmp_path, once, write=True) == "ok"
    assert len(attempts) == 2 and prompts == [(tmp_path, True)]

    def blocked():
        attempts.append(1)
        raise PermissionError("Operation not permitted")

    with pytest.raises(DesignError, match="无法访问工程"):
        dialogs.project_access(None, tmp_path, blocked)
    assert len(attempts) == 4 and len(prompts) == 2
    monkeypatch.setattr(dialogs, "folder_access", lambda *args, **kw: False)
    assert dialogs.project_access(None, tmp_path, blocked) is None
    assert len(attempts) == 5
    with pytest.raises(FileNotFoundError):
        dialogs.project_access(None, tmp_path, lambda: (tmp_path / "不存在").read_bytes())


def test_external_python_isolated_from_bundle(tmp_path, monkeypatch):
    from designer.runtime.processes import child_environment

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    monkeypatch.setenv("QT_PLUGIN_PATH", str(tmp_path / "plugins"))
    outside = str(tmp_path.parent / "system")
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path), outside, str(tmp_path / "bin")]))
    env = child_environment()
    assert not env.contains("QT_PLUGIN_PATH") and not env.contains("PYTHONPATH")
    assert env.value("PATH") == outside
    assert child_environment(embedded=True).contains("QT_PLUGIN_PATH")


def test_embedded_child_mode_and_traceback(tmp_path):
    script = tmp_path / "app_查看.py"
    script.write_text(
        "import sys\nfrom pathlib import Path\n"
        "assert Path.cwd()==Path(__file__).parent and sys.argv==[__file__]\n"
        "print('内置运行')\nraise RuntimeError('业务错误')",
        encoding="utf-8",
    )
    from pathlib import Path

    command = [sys.executable, str(Path(__file__).parents[1] / "QtEasyDesigner.py"), "--run-project"]
    result = subprocess.run(
        [*command, str(script)], check=False, capture_output=True, encoding="utf-8", timeout=15
    )
    assert result.returncode == 1 and "内置运行" in result.stdout
    assert "RuntimeError: 业务错误" in result.stderr
    assert subprocess.run([*command, "错误.json"], check=False, timeout=15).returncode == 2


@pytest.mark.skipif(os.name == "nt", reason="POSIX exec permissions")
def test_permission_denied_after_successful_probe_recovers_once(tmp_path, qtbot):
    # The executable is valid during detection but is no longer executable at launch.
    executable = tmp_path / "python3"
    executable.write_text("""#!/bin/sh
chmod 600 "$0"
echo 'QTED_PYTHON={"python":"3.15","qt":"6.12.1","error":""}'
""")
    executable.chmod(0o700)
    entry = tmp_path / "app_登录窗口.py"
    entry.write_text("with open('count', 'a') as f: f.write('1')\nprint('已恢复')", encoding="utf-8")
    runner = Runner()
    output = []
    runner.output.connect(output.append)
    with qtbot.waitSignal(runner.running, check_params_cb=lambda value: not value, timeout=10000):
        runner.start(str(executable), entry)
    log = "".join(output)
    assert "解释器启动失败" in log and log.count("已自动切换") == 1
    assert "已恢复" in log and "退出代码 0" in log
    assert (tmp_path / "count").read_text() == "1" and not runner.active


def test_stop_during_recovery_prevents_launch(tmp_path, qtbot):
    runner = Runner()
    runner.entry = tmp_path / "app_取消.py"
    runner.selected = "invalid"
    runner.entry.write_text("raise AssertionError('should never run')", encoding="utf-8")
    runner.recovered.connect(lambda *_: runner.stop())
    with qtbot.waitSignal(runner.running, check_params_cb=lambda flag: not flag, timeout=1000):
        assert runner.recover("无法启动")
    assert not runner.active and not runner.process.program()

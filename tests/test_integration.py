import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

from designer.project.storage import Project
from designer.runtime.integration import Editor, Runner


def test_plugin_request(legacy, qtbot):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            self.send_response(200)
            self.end_headers()

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    try:
        project, _ = Project.open(legacy)
        editor = Editor()
        with qtbot.waitSignal(editor.status, timeout=3500):
            editor.open(project, "按钮5被点击", port=server.server_port)
        u = urlsplit(requests.pop())
        assert u.path == "/myserver"
        assert parse_qs(u.query) == {
            "type": ["target"],
            "file": ["app_启动窗口.py"],
            "def": [str(project.app.read_text().index("def 按钮5被点击"))],
        }
    finally:
        server.server_close()
        thread.join(2)


def test_runner_args_and_stdout(tmp_path, qtbot):
    entry = tmp_path / "程序 ; 执行.py"
    entry.write_text('print("中文输出")\nraise SystemExit(7)', encoding="utf8")
    runner = Runner()
    lines = []
    runner.output.connect(lines.append)
    with qtbot.waitSignal(runner.running, check_params_cb=lambda state: not state, timeout=5000):
        runner.start(sys.executable, entry)
    output = "".join(lines)
    assert "中文输出" in output
    assert "退出代码 7" in output


def test_editor_cli_fallback_uses_argument_list(legacy, qtbot, monkeypatch, tmp_path):
    from PySide6.QtCore import QProcess

    project, _ = Project.open(legacy)
    calls = []

    def launch(program, args):
        calls.append((program, args))
        return True, 1

    monkeypatch.setattr(QProcess, "startDetached", launch)
    monkeypatch.setattr("designer.runtime.editors.find_editor", lambda kind: "")
    program = str(tmp_path / "PyCharm IDE/charm")
    editor = Editor()
    line = project.application().location("按钮5被点击")[0]
    with qtbot.waitSignal(editor.status):
        editor.open(project, "按钮5被点击", command=program)
    assert calls == [(program, ["--line", str(line), str(project.app)])]
    with qtbot.waitSignal(editor.fallback) as signal:
        editor.open(project, "按钮5被点击")
    assert signal.args == [str(project.app), line]


def test_prefer_project_interpreter_and_manual_override(tmp_path, monkeypatch):
    import pytest

    from designer.core.document import DesignError
    from designer.runtime.integration import interpreter

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    from designer.runtime.python_env import BUILTIN

    assert interpreter(tmp_path) == BUILTIN
    project_python = tmp_path / ".venv/bin/python"
    project_python.parent.mkdir(parents=True)
    project_python.touch()
    if os.name != "nt":
        assert interpreter(tmp_path) == BUILTIN
        project_python.chmod(0o700)
    assert interpreter(tmp_path) == str(project_python)
    assert interpreter(tmp_path, sys.executable) == sys.executable
    with pytest.raises(DesignError, match="找不到 Python"):
        Runner().start(str(tmp_path / "absent"), tmp_path / "程序.py")


def test_runner_explains_missing_pyside(tmp_path, qtbot):
    entry = tmp_path / "缺依赖.py"
    entry.write_text("raise ModuleNotFoundError(\"No module named 'PySide6'\")\n", encoding="utf-8")
    runner = Runner()
    output = []
    runner.output.connect(output.append)
    with qtbot.waitSignal(runner.running, check_params_cb=lambda state: not state, timeout=5000):
        runner.start(sys.executable, entry)
    assert "所选 Python 缺少 PySide6" in "".join(output)

import os
import subprocess
import sys

import pytest

from designer.codegen.source import Application
from designer.components import CATALOG
from designer.core.document import DesignError, Document, Node
from designer.project.serialization import upgraded
from designer.project.storage import InterruptedSave, Project, recover


def sample():
    doc = Document.new()
    doc.root.children = [
        Node.create("QPushButton", "按钮1", 标题="\\多行\"\n'标题"),
        Node.create("QPushButton", "按钮2"),
    ]
    for n in doc.root.children:
        n.events["被点击"] = "查询"
    return doc


def run(directory, code):
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=directory,
        text=True,
        env={**os.environ, "PYTHONPATH": "", "PYTHONUTF8": "1"},
        timeout=20,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def test_code_is_standalone_and_business_is_preserved(tmp_path):
    path = tmp_path / "测试 窗口" / "启动窗口.json"
    path.parent.mkdir()
    doc = sample()
    p = Project.plan(doc, path).commit()
    assert (path.parent / "qtefun/组件/主窗口.py").exists()
    assert not (path.parent / "qtefun/.git").exists()
    assert p.app.read_text().count("def 查询(") == 1
    assert Project.plan(doc, path, p).changes == {}
    text = p.app.read_text().replace("pass", 'print("业务逻辑")')
    p.app.write_bytes(text.replace("\n", "\r\n").encode())
    edited = p.app.read_bytes()
    doc.root.children[1].props["标题"] = "二"
    plan = Project.plan(doc, path, p)
    assert "app_启动窗口.py" not in plan.changes
    with pytest.raises(DesignError, match="外部编辑"):
        plan.commit()
    p = plan.commit(confirmed=True)
    assert p.app.read_bytes() == edited
    result = run(
        path.parent,
        """from app_启动窗口 import *
app = QApplication([])
w = MainWin()
assert w.按钮2.标题 == "二"
w.ui.按钮1.click()
w.ui.按钮2.click()
""",
    )
    assert result == ["业务逻辑"] * 2
    doc.root.children[0].events["被松开"] = "释放"
    p = Project.plan(doc, path, p).commit(confirmed=True)
    assert b"\r\n" in p.app.read_bytes()
    assert 'print("业务逻辑")' in p.app.read_text()
    assert "def 释放(" in p.app.read_text()
    assert Project.plan(doc, path, p).changes == {}


@pytest.mark.parametrize("mode", ["中文", "原生"])
def test_all_controls_standalone(tmp_path, mode):
    doc = Document.new(mode=mode)
    doc.root.props["布局"] = "网格布局"
    for spec in list(CATALOG.values())[1:]:
        child = Node.create(spec.qt, spec.name + "1")
        child.events = {key: child.name + key for key in spec.events}
        doc.root.children.append(child)
    path = tmp_path / "启动窗口.json"
    Project.plan(doc, path).commit()
    assert (tmp_path / "qtefun").exists() == (mode == "中文")
    run(
        tmp_path,
        """from app_启动窗口 import *
app = QApplication([])
w=MainWin()
assert w.ui.时钟1.isActive() and w.ui.时钟1.interval()==1000
assert w.ui.表格1.rowCount()==3
assert w.ui.表格1.columnCount()==2
assert w.centralWidget().layout().count()>=10
w.ui.按钮1.click()
""",
    )


def test_legacy_business_and_upgrade(legacy):
    app = legacy.with_name("app_启动窗口.py")
    app.write_text(app.read_text().replace('print("按钮1被点击")', 'print("手写查询")'))
    p, doc = Project.open(legacy)
    doc.root.children[0].props["标题"] = "查询"
    plan = Project.plan(doc, legacy, p)
    assert plan.notices
    p = plan.commit(confirmed=True)
    assert not (legacy.parent / "bind_启动窗口.py").exists()
    source = app.read_bytes()
    assert "手写查询" in source.decode()
    assert not Project.plan(doc, legacy, p).changes
    upgraded_doc = upgraded(doc)
    dest = legacy.with_name("新版.json")
    new = Project.plan(upgraded_doc, dest, p).commit()
    assert app.read_bytes() == source
    assert new.app != app
    for name in ("启动窗口", "新版"):
        result = run(
            legacy.parent,
            f"""from app_{name} import *
app = QApplication([])
w=MainWin()
assert w.ui.按钮1.text()=="查询"
w.ui.按钮1.click()
w.ui.按钮2.click()
w.ui.按钮5.click()""",
        )
        assert result.count("手写查询") == 2
        assert result.count("按钮5被点击") == 1


def test_marker_damage_aborts_before_write(legacy):
    app = legacy.with_name("app_启动窗口.py")
    app.write_text(app.read_text().replace("# ==导入模块===", "# 标记丢失"))
    before = legacy.read_bytes()
    p, doc = Project.open(legacy)
    with pytest.raises(DesignError, match="标记"):
        Project.plan(doc, legacy, p)
    assert legacy.read_bytes() == before


def test_rollback_and_interrupted_recovery(tmp_path, monkeypatch):
    path = tmp_path / "启动窗口.json"
    doc = sample()
    p = Project.plan(doc, path).commit()
    doc.root.children[0].events["被按下"] = "按下"
    plan = Project.plan(doc, path, p)
    original = os.replace
    for error in [OSError, KeyboardInterrupt]:
        calls = []

        def fail(source, target, calls=calls, error=error):
            calls.append(target)
            if len(calls) == 2:
                raise error("interrupted")
            original(source, target)

        with monkeypatch.context() as mp:
            mp.setattr(os, "replace", fail)
            with pytest.raises(error):
                plan.commit(confirmed=True)
        if error is KeyboardInterrupt:
            with pytest.raises(InterruptedSave):
                Project.open(path)
            recover(path)
        assert Project.open(path)[0].snapshot == p.snapshot


def test_concurrent_change(tmp_path):
    path = tmp_path / "启动窗口.json"
    doc = sample()
    p = Project.plan(doc, path).commit()
    with pytest.raises(DesignError):
        Project.plan(doc, path)
    plan = Project.plan(doc, path, p)
    p.app.write_bytes(b"# change")
    with pytest.raises(DesignError, match="确认期间"):
        plan.commit(confirmed=True)
    assert p.app.read_bytes() == b"# change"
    path.write_bytes(b"{}")
    with pytest.raises(DesignError, match="外部"):
        Project.plan(doc, path, p)


def test_ast_preserves_existing_methods_and_offsets():
    app = Application('# 😀\nclass MainWin:\n    def 原有事件(self):\n        print("def 新事件")')
    assert app.location("原有事件") == (3, 24)
    out = app.add_methods(["原有事件", "新事件", "新事件"])
    assert out.count("def 新事件(") == 1
    assert out.startswith(app.text)


def test_legacy_handwritten_in_generated_area_is_refused(legacy):
    app = legacy.with_name("app_启动窗口.py")
    app.write_text(
        app.read_text().replace("# ==绑定事件===", "self.手写 = 42\n        # ==绑定事件===")
    )
    p, doc = Project.open(legacy)
    with pytest.raises(DesignError, match="其他逻辑"):
        Project.plan(doc, legacy, p)


def test_modern_editor_changes_and_copy(tmp_path):
    doc = sample()
    path = tmp_path / "启动窗口.json"
    p = Project.plan(doc, path).commit()
    text = p.app.read_text()
    text = text.replace("pass", 'print("中文\u2028换行 # ==绑定事件==")')
    p.app.write_bytes(text.encode("utf-8-sig"))
    doc.root.children[0].events["被松开"] = "释放"
    p = Project.plan(doc, path, p).commit(confirmed=True)
    saved = p.app.read_bytes()
    copy = Project.plan(doc, tmp_path / "新窗口.json", p).commit()
    assert copy.app.read_bytes() == saved.replace("bind_启动窗口".encode(), "bind_新窗口".encode())
    assert "def 释放" in saved.decode()
    assert "中文\u2028换行" in saved.decode()
    assert saved.startswith(b"\xef\xbb\xbf")
    doc.root.children[0].name = "释放"
    del doc.root.children[0].events["被松开"]
    with pytest.raises(DesignError, match="冲突"):
        Project.plan(doc, path, p)


def test_corrupt_legacy_does_not_damage_files(tmp_path, legacy):
    app = legacy.with_name("app_启动窗口.py")
    data = app.read_bytes()
    app.write_bytes(data + b"def broken(\n")
    before = legacy.read_bytes()
    p, doc = Project.open(legacy)
    with pytest.raises(DesignError, match="语法错误"):
        Project.plan(doc, legacy, p)
    assert legacy.read_bytes() == before
    assert app.read_bytes() == data + b"def broken(\n"


def test_generated_page_hierarchy(tmp_path, qapp):
    from designer.core.session import Session

    s = Session(Document.new(mode="原生"))
    tabs = s.insert("QTabWidget")
    first, second = s.nodes[tabs].children
    s.set_property("页标题", "第二页", [second.id])
    s.set_property("当前页", 1, [tabs])
    s.insert("QPushButton", parent=second.id)
    s.insert("QLineEdit", parent=first.id)
    area = s.insert("QScrollArea")
    s.insert("QDateEdit", parent=area)
    split = s.insert("QSplitter")
    s.insert("QTimeEdit", parent=split)
    s.insert("QDoubleSpinBox", parent=split)
    s.set_property("数值", 1.25)
    project = Project.plan(s.doc, tmp_path / "启动窗口.json").commit()
    doc = Project.open(project.path)[1]
    assert doc == s.doc
    run(
        tmp_path,
        """from app_启动窗口 import *
app=QApplication([])
w=MainWin()
assert w.选项卡1.count()==2
assert w.选项卡1.currentIndex()==1
assert w.选项卡1.tabText(1)=="第二页"
assert w.按钮1.parent()==w.选项卡1.currentWidget()
assert w.单行编辑框1.parent()==w.选项卡1.widget(0)
assert w.日期编辑框1.parent()==w.滚动容器1.widget()
assert w.分割器1.count()==2
assert w.小数编辑框1.value()==1.25
assert w.时间编辑框1.time().hour()==12
""",
    )


@pytest.mark.parametrize(
    "line", ["self.加载历史()", "self.按钮1 = 代理(self.ui.按钮1)", "# 我手写的备注"]
)
def test_manual_work_in_classic_bindings_blocks_overwrite(legacy, line):
    p, doc = Project.open(legacy)
    before = p.app.read_text().replace("# ==绑定事件===", line + "\n        # ==绑定事件===").encode()
    p.app.write_bytes(before)
    with pytest.raises(DesignError, match="手写注释|其他逻辑"):
        Project.plan(doc, legacy, p)
    assert p.app.read_bytes() == before


def test_legacy_custom_startup_can_be_unbound(legacy):
    project, doc = Project.open(legacy)
    doc.root.events["创建完毕"] = "初始化"
    project = Project.plan(doc, legacy, project).commit(confirmed=True)
    project, doc = Project.open(legacy)
    assert doc.root.events["创建完毕"] == "初始化"
    doc.root.events.clear()
    project = Project.plan(doc, legacy, project).commit(confirmed=True)
    assert not Project.open(legacy)[1].root.events
    assert "self.初始化()" not in project.app.read_text()
    assert "def 初始化(" in project.app.read_text()


def test_backup_validation_and_readonly_files(tmp_path):
    path = tmp_path / "启动窗口.json"
    doc = sample()
    p = Project.plan(doc, path).commit()
    doc.root.props["标题"] = "第二次保存"
    plan = Project.plan(doc, path, p)
    backup = tmp_path / ".qted-启动窗口.backup"
    other = backup / "工作日志"
    other.write_bytes(b"mine")
    with pytest.raises(DesignError, match="无法验证"):
        plan.commit()
    assert other.read_bytes() == b"mine"
    other.rename(tmp_path / other.name)
    path.chmod(0o444)
    try:
        with pytest.raises(DesignError, match="只读"):
            plan.commit()
    finally:
        path.chmod(0o644)
    assert Project.open(path)[0].snapshot == p.snapshot
    assert not (tmp_path / ".qted-启动窗口.pending").exists()
    plan.commit()
    assert (backup / path.name).read_bytes() == p.snapshot[path.name]
    (backup / path.name).write_bytes(b"changed")
    p, doc = Project.open(path)
    doc.root.props["标题"] = "第三次保存"
    with pytest.raises(DesignError, match="无法验证"):
        Project.plan(doc, path, p).commit()
    assert (backup / path.name).read_bytes() == b"changed"


def test_external_changes_to_generated_files_and_missing_business(tmp_path):
    path = tmp_path / "主窗口.json"
    doc = sample()
    p = Project.plan(doc, path).commit()
    ui = tmp_path / "ui_主窗口.py"
    ui.write_bytes(ui.read_bytes() + b"# handmade\n")
    with pytest.raises(DesignError, match="外部"):
        Project.plan(doc, path, p)
    p, doc = Project.open(path)
    plan = Project.plan(doc, path, p)
    assert "-# handmade" in plan.diff()
    with pytest.raises(DesignError, match="手动修改"):
        plan.commit()
    assert ui.read_bytes().endswith(b"# handmade\n")
    p.app.rename(tmp_path / "moved.py")
    with pytest.raises(DesignError, match="移走"):
        Project.plan(doc, tmp_path / "副本.json", p)


def test_partial_preparation_never_publishes_invalid_journal(tmp_path, monkeypatch):
    from designer.project import storage

    path = tmp_path / "主窗口.json"
    doc = sample()
    p = Project.plan(doc, path).commit()
    doc.root.props["标题"] = "新标题"
    save_file = storage._save_file

    def interrupt(file, data):
        if file.name == "changes.json":
            raise KeyboardInterrupt()
        save_file(file, data)

    monkeypatch.setattr(storage, "_save_file", interrupt)
    with pytest.raises(KeyboardInterrupt):
        Project.plan(doc, path, p).commit()
    assert Project.open(path)[0].snapshot == p.snapshot
    assert not list(tmp_path.glob(".qted-*.pending"))


def test_recovery_keeps_external_work_intact(tmp_path, monkeypatch):
    path = tmp_path / "主窗口.json"
    doc = sample()
    p = Project.plan(doc, path).commit()
    doc.root.props["标题"] = "新标题"
    replace = os.replace

    def interrupt(source, target):
        replace(source, target)
        raise KeyboardInterrupt()

    with monkeypatch.context() as m:
        m.setattr(os, "replace", interrupt)
        with pytest.raises(KeyboardInterrupt):
            Project.plan(doc, path, p).commit()
    pending = tmp_path / ".qted-主窗口.pending"
    other = pending / "其他文件"
    other.write_bytes(b"mine")
    with pytest.raises(DesignError, match="无法验证"):
        recover(path)
    assert other.read_bytes() == b"mine"
    other.rename(tmp_path / other.name)
    altered = tmp_path / "ui_主窗口.py"
    altered.write_bytes(b"edited after crash")
    with pytest.raises(DesignError, match="外部修改"):
        recover(path)
    assert altered.read_bytes() == b"edited after crash"


def test_size_lock_respects_design_changes_and_matches_export(tmp_path, qapp):
    from designer.core.presentation import render
    from designer.templates import login

    doc = login()
    design, _ = render(doc.root, design=True)
    assert design.maximumWidth() > 480
    design.resize(500, 410)
    doc.root.rect = design.geometry().getRect()
    design.deleteLater()
    preview, _ = render(doc.root)
    assert preview.minimumSize() == preview.maximumSize() == preview.size()
    assert preview.size().toTuple() == (500, 410)
    preview.deleteLater()
    Project.plan(doc, tmp_path / "登录窗口.json").commit()
    run(
        tmp_path,
        """from app_登录窗口 import *
app = QApplication([])
w = MainWin()
assert w.size().toTuple()==(500,410)
assert w.minimumSize()==w.maximumSize()==w.size()
""",
    )
    assert Document.new().root.props["固定大小"] is False


def test_extended_chinese_widgets_and_qt_signals(tmp_path):
    doc = Document.new()
    doc.root.children = [
        Node.create("QComboBox", "城市", 列表项="杭州\n上海"),
        Node.create("QSpinBox", "数量"),
        Node.create("QDoubleSpinBox", "单价"),
        Node.create("QSlider", "音量"),
        Node.create("QDateEdit", "日期框"),
        Node.create("QTimeEdit", "时间框"),
        Node.create("QKeySequenceEdit", "按键"),
        Node.create("QTabWidget", "分页"),
    ]
    doc.root.children[-1].children = [
        Node.create("QWidget", "首页"),
        Node.create("QWidget", "设置页"),
    ]
    Project.plan(doc, tmp_path / "启动窗口.json").commit()
    run(
        tmp_path,
        """from app_启动窗口 import QApplication, MainWin
app = QApplication([])
w = MainWin()
changes = []
w.城市.currentTextChanged.connect(changes.append)
w.城市.现行选中项 = 1
assert w.城市.内容 == "上海" and changes == ["上海"]
assert w.城市.对象 is w.ui.城市
w.数量.置值(4)
w.单价.置值(12.5)
assert w.单价.取值() * w.数量.取值() == 50
w.音量.置当前值(30)
assert w.音量.取当前值() == 30
w.日期框.置日期(2026, 10, 5)
w.时间框.置时间(12, 34, 56)
assert w.日期框.取日期().day() == 5 and w.时间框.取时间().second() == 56
w.按键.内容 = 'F6'
assert w.按键.内容 == 'F6'
w.分页.现行子夹 = 1
assert w.分页.取子夹名称(w.分页.现行子夹) == "设置页"
""",
    )


def test_existing_runtime_without_new_wrapper_keeps_native_access(tmp_path):
    doc = Document.new()
    path = tmp_path / "启动窗口.json"
    previous = Project.plan(doc, path).commit()
    runtime = tmp_path / "qtefun/组件"
    (runtime / "组合框.py").unlink()
    marker = runtime / "自定义.py"
    marker.write_text("raise AssertionError('请勿导入工程代码')", encoding="utf8")
    doc.root.children.append(Node.create("QComboBox", "城市", 列表项="苏州"))
    Project.plan(doc, path, previous).commit()
    assert not (runtime / "组合框.py").exists()
    assert marker.is_file()
    run(
        tmp_path,
        """from app_启动窗口 import QApplication, MainWin
app = QApplication([])
w = MainWin()
assert w.城市 is w.ui.城市
assert w.城市.currentText() == "苏州"
""",
    )
    doc.version = 1
    with pytest.raises(DesignError, match="旧格式"):
        doc.validate()


def test_ledger_widgets_match_preview_and_standalone(qapp, tmp_path):
    from PySide6.QtCore import QDate
    from PySide6.QtWidgets import QAbstractItemView, QHeaderView

    from designer.core.presentation import render

    doc = Document.new("收支", mode="原生")
    table = Node.create(
        "QTableWidget",
        "明细",
        表头="日期\n金额",
        只读=True,
        整行选择=True,
        单选=True,
        显示网格=False,
        显示行号=False,
        列宽模式="均分宽度",
        交替行色=True,
        行高=38,
    )
    day = Node.create("QDateEdit", "记账日期", 默认今天=True)
    amount = Node.create("QDoubleSpinBox", "金额框", 前缀="¥ ", 后缀=" 元", 最大值=5000)
    doc.root.children.extend([table, day, amount])
    form, objects = render(doc.root, tmp_path)
    t = objects[table.id]
    assert t.editTriggers() == QAbstractItemView.EditTrigger.NoEditTriggers
    assert t.selectionBehavior() == QAbstractItemView.SelectionBehavior.SelectRows
    assert t.horizontalHeader().sectionResizeMode(0) == QHeaderView.ResizeMode.Stretch
    assert t.verticalHeader().isHidden() and not t.showGrid()
    assert objects[day.id].date() == QDate.currentDate()
    assert objects[amount.id].prefix() == "¥ "
    form.close()
    Project.plan(doc, tmp_path / "收支.json").commit()
    run(
        tmp_path,
        """from app_收支 import *
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QAbstractItemView as V, QHeaderView
app=QApplication([])
w=MainWin()
t=w.明细
assert t.editTriggers()==V.EditTrigger.NoEditTriggers
assert t.selectionBehavior()==V.SelectionBehavior.SelectRows
assert t.selectionMode()==V.SelectionMode.SingleSelection
assert t.horizontalHeader().sectionResizeMode(0)==QHeaderView.ResizeMode.Stretch
assert t.verticalHeader().defaultSectionSize()==38 and t.verticalHeader().isHidden()
assert not t.showGrid() and t.alternatingRowColors()
assert w.记账日期.date()==QDate.currentDate()
assert w.金额框.suffix()==' 元'
""",
    )

import pytest
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit, QMessageBox

from designer.application import arguments
from designer.panels.toolbox import keywords
from designer.ui.main_window import MainWindow

LEFT = Qt.MouseButton.LeftButton
CTRL = Qt.KeyboardModifier.ControlModifier
KEY = Qt.Key


@pytest.fixture
def window(qtbot, tmp_path, monkeypatch):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    w = MainWindow(settings=settings)
    qtbot.addWidget(w)
    w.resize(1340, 880)
    w.show()
    qtbot.waitExposed(w)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Discard)
    yield w
    for i in range(w.tabs.count()):
        w.tabs.widget(i).session.history.setClean()


def test_startup(window, qtbot):
    w = window
    assert w.tabs.count() == 1 and w.session.selected[0].name == "登录按钮"
    assert w.canvas.form.isVisible() is False
    assert w.tree.selectedItems()[0].text(0) == "登录按钮"
    assert w.new_button.visibleRegion().boundingRect().width() == w.new_button.width()
    assert w.inspector.rows["标题"].text(1) == "登录"
    first = w.canvas.image
    w.apply_theme("深色")
    assert w.canvas.image == first
    assert w.canvas.theme.dark
    preview = w.preview()
    assert preview.isVisible()
    assert preview.findChild(QLineEdit, "密码编辑框").echoMode() == QLineEdit.EchoMode.Password
    preview.close()
    qtbot.waitUntil(lambda: len(w.previews) == 0)
    w.activateWindow()
    qtbot.waitUntil(w.isActiveWindow)
    QTest.mouseClick(w.new_button, LEFT)
    assert w.tabs.count() == 2
    assert len(w.session.nodes) == 1
    w.canvas.place("QPushButton")
    QTest.keyClick(w.canvas, KEY.Key_Right)
    assert w.session.selected[0].rect[0] == 25
    w.tabs.setCurrentIndex(0)
    assert w.session.history.count() == 0
    w.tabs.setCurrentIndex(1)
    QTest.keyClick(w.canvas, KEY.Key_Z, CTRL)
    assert w.session.selected[0].rect[0] == 24
    w.close_tab(1)
    assert w.tabs.count() == 1


def test_inspector_edit_and_undo(window, qtbot):
    w = window
    inspector = w.inspector
    t = inspector.tree
    item = inspector.rows["标题"]
    point = t.visualItemRect(item).center()
    point.setX(t.columnViewportPosition(1) + 40)
    QTest.mouseClick(t.viewport(), LEFT, pos=point)
    editor = t.findChild(QLineEdit, "propertyEditor")
    assert editor is not None
    editor.setText("确认")
    QTest.keyClick(editor, KEY.Key_Return)
    qtbot.waitUntil(lambda: w.session.selected[0].props["标题"] == "确认")
    assert w.canvas.widgets[w.session.view.selected[0]].text() == "确认"
    assert "*" in w.tabs.tabText(0)
    QTest.keyClick(w.canvas, KEY.Key_Z, CTRL)
    qtbot.waitUntil(lambda: inspector.rows["标题"].text(1) == "登录")
    assert w.session.history.isClean()
    item = inspector.rows["禁用"]
    t.scrollToItem(item)
    point = t.visualItemRect(item).center()
    point.setX(t.columnViewportPosition(1) + 40)
    QTest.mouseClick(t.viewport(), LEFT, pos=point)
    assert w.session.selected[0].props["禁用"]
    assert not w.canvas.widgets[w.session.view.selected[0]].isEnabled()


def test_toolbox(window, qtbot):
    w = window
    for word in ("an", "anniu", "按钮", "qpushbutton", "button"):
        assert word in keywords("QPushButton")
    w.toolbox.filter.setText("anniu")
    QTest.keyClick(w.toolbox.filter, KEY.Key_Return)
    assert w.session.selected[0].qt == "QPushButton"
    assert len(w.session.nodes) == 10
    w.edit("duplicate")
    assert len(w.session.nodes) == 11
    w.edit("delete")
    assert len(w.session.nodes) == 10
    w.session.history.undo()
    assert len(w.session.nodes) == 11


def test_save_open_and_run(window, qtbot, tmp_path, monkeypatch):
    w = window
    path = tmp_path / "测试窗口.json"
    assert w.save_to(path)
    assert w.page.project.path == path
    w.session.set_property("标题", "提交")
    assert w.save()
    w.close_tab(0)
    w.open_path(tmp_path / "bind_测试窗口.py")
    assert w.session.doc.root.children[-1].props["标题"] == "提交"
    w.open_path(tmp_path / "app_测试窗口.py")
    assert w.tabs.count() == 2
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    w.run()
    qtbot.waitUntil(lambda: w.runner.active)
    assert w.actions_by_key["stop"].isVisible()
    QTest.qWait(300)
    assert w.runner.active
    w.runner.stop()
    assert not w.runner.active
    assert w.actions_by_key["run"].isVisible()
    assert "程序已停止" in w.console.toPlainText()


def test_legacy_switch_and_migration(window, legacy, tmp_path, qtbot):
    w = window
    w.open_path(legacy)
    assert w.actions_by_key["upgrade"].isEnabled()
    old = legacy.read_bytes()
    w.save_to(tmp_path / "副本.json", True)
    assert w.session.doc.version == 2
    assert not w.actions_by_key["upgrade"].isEnabled()
    assert legacy.read_bytes() == old
    assert (tmp_path / "bind_副本.py").exists()


def test_plugin_arguments():
    options = arguments(["文件路径=/projects/测试 窗口/app_我的_窗口.py", "port=9011"])
    assert options.port == 9011
    assert options.paths == ["/projects/测试 窗口/app_我的_窗口.py"]


def test_commit_in_place_editor_on_save(window, qtbot, tmp_path):
    w = window
    path = tmp_path / "界面.json"
    assert w.save_to(path)
    w.inspector.edit("标题")
    editor = w.inspector.tree.findChild(QLineEdit, "propertyEditor")
    assert editor is not None
    editor.setText("无需回车")
    QTest.keyClick(editor, KEY.Key_S, CTRL)
    qtbot.waitUntil(lambda: "无需回车" in path.read_text(encoding="utf-8"), timeout=1000)
    assert w.session.history.isClean()


def test_new_event_and_editor_request(window, tmp_path, qtbot, monkeypatch):
    from designer.ui import dialogs

    w = window
    path = tmp_path / "界面.json"
    assert w.save_to(path)
    clicked = []
    monkeypatch.setattr(w.editor, "open", lambda p, name, **kw: clicked.append((p.app, name)))
    monkeypatch.setattr(dialogs, "confirm_diff", lambda owner, plan: True)
    n = w.session.selected[0]
    w.jump(n.id, "被松开")
    app = w.page.project.app
    assert clicked == [(app, "登录按钮被松开")]
    w.jump(n.id, "被松开")
    assert app.read_text(encoding="utf8").count("def 登录按钮被松开(") == 1
    w.session.bind(n.id, "被松开", "")
    assert w.save()
    assert "def 登录按钮被松开(" in app.read_text(encoding="utf8")
    app.write_text("print(", encoding="utf8")
    w.open_editor()
    assert clicked[-1] == (app, "")


def test_event_editor_and_filter(window, tmp_path, qtbot, monkeypatch):
    from PySide6.QtWidgets import QComboBox

    from designer.ui import dialogs

    w = window
    w.save_to(tmp_path / "登录窗口.json")
    w.find_object()
    w.object_search.setText("密码")
    assert {r.text(0) for r in w.tree.rows.values() if not r.isHidden()} == {
        "登录窗口",
        "密码编辑框",
        "密码标签",
    }
    w.object_search.clear()
    ins = w.inspector
    ins.tabs.setCurrentIndex(1)
    item = ins.rows["被按下"]
    v = ins.tree.viewport()
    pt = ins.tree.visualItemRect(item).center()
    pt.setX(ins.tree.columnViewportPosition(1) + 28)
    QTest.mouseClick(v, LEFT, pos=pt)
    edit = ins.tree.findChild(QComboBox, "propertyEditor")
    assert edit.findText("登录按钮被点击") != -1
    edit.setEditText("共享入口")
    QTest.keyClick(edit, KEY.Key_Return)
    qtbot.waitUntil(lambda: w.session.selected[0].events.get("被按下") == "共享入口")
    qtbot.waitUntil(lambda: ins.rows["被按下"].text(1) == "共享入口")
    jumped = []
    monkeypatch.setattr(w.editor, "open", lambda project, name, **kw: jumped.append(name))
    monkeypatch.setattr(dialogs, "confirm_diff", lambda owner, plan: True)
    pt.setX(ins.tree.columnViewportPosition(2) + 12)
    QTest.mouseClick(v, LEFT, pos=pt)
    assert jumped == ["共享入口"]


def test_drawing_with_palette_and_tree(window, qtbot):
    w = window
    w.new_blank()
    t = w.toolbox.tree
    row = t.topLevelItem(0).child(0)
    pt = t.visualItemRect(row).center()
    QTest.mouseClick(t.viewport(), LEFT, pos=pt)
    assert w.canvas.tool == "QPushButton"
    start = w.canvas.to_canvas(QPoint(30, 30))
    QTest.mouseClick(w.canvas, LEFT, pos=start)
    assert w.canvas.tool is None
    assert w.session.selected[0].qt == "QPushButton"
    i = w.session.selected[0].id
    qtbot.waitUntil(lambda: i in w.tree.rows)
    row = w.tree.rows[i]
    pt = w.tree.visualItemRect(row).center()
    pt.setX(w.tree.columnViewportPosition(2) + 10)
    QTest.mouseClick(w.tree.viewport(), LEFT, pos=pt)
    assert w.session.has_flag("locked", i)
    assert w.canvas.hit(start) != i


def test_toolbox_double_click_and_title_from_event_tab(window, qtbot):
    w = window
    w.new_blank()
    t = w.toolbox.tree
    row = t.topLevelItem(0).child(0)
    pt = t.visualItemRect(row).center()
    QTest.mouseClick(t.viewport(), LEFT, pos=pt)
    QTest.mouseDClick(t.viewport(), LEFT, pos=pt)
    qtbot.waitUntil(lambda: len(w.session.nodes) == 2)
    assert w.session.selected[0].qt == "QPushButton"
    assert w.canvas.tool is None
    w.inspector.tabs.setCurrentIndex(1)
    w.edit_title()
    ed = w.inspector.tree.findChild(QLineEdit, "propertyEditor")
    ed.setText("发送")
    QTest.keyClick(ed, KEY.Key_Return)
    qtbot.waitUntil(lambda: w.session.selected[0].props["标题"] == "发送")
    assert w.session.selected[0].name == "按钮1"


def test_mixed_values_and_per_component_defaults(window, qtbot):
    w = window
    w.new_blank()
    s = w.session
    a = s.insert("QPushButton", (12, 12))
    b = s.insert("QLabel", (120, 10))
    s.select([a, b])
    s.set_property("标题", "第一个", [a])
    s.set_property("标题", "第二个", [b])
    w.update_panels()
    assert w.inspector.rows["标题"].text(1) == "多个值"
    w.inspector.edit("标题")
    w.inspector.finish_edit()
    assert [n.props["标题"] for n in s.selected] == ["第一个", "第二个"]
    w.inspector.reset_value()
    assert [n.props["标题"] for n in s.selected] == ["按钮1", "标签1"]
    s.history.undo()
    assert [n.props["标题"] for n in s.selected] == ["第一个", "第二个"]


def test_image_paths_survive_save_as_copy_and_undo(window, tmp_path, qtbot):
    from PySide6.QtGui import QPixmap

    from designer.project.storage import Project

    source = tmp_path / "项目一"
    dest = tmp_path / "项目二"
    source.mkdir()
    dest.mkdir()
    image = source / "图标.png"
    pixmap = QPixmap(48, 24)
    pixmap.fill(Qt.GlobalColor.red)
    assert pixmap.save(str(image))
    w = window
    w.new_blank()
    i = w.session.insert("QLabel")
    w.session.set_property("图片", str(image))
    old = source / "窗口.json"
    assert w.save_to(old)
    assert Project.open(old)[1].nodes()[i].props["图片"] == "图标.png"
    w.close_tab(w.tabs.currentIndex())
    w.open_path(old)
    w.session.select([i])
    w.session.set_property("缩放图片", True)
    assert w.save_to(dest / "新窗口.json")
    w.session.history.undo()
    assert not w.canvas.widgets[i].pixmap().isNull()
    assert Project.open(dest / "新窗口.json")[1].nodes()[i].props["图片"] == "../项目一/图标.png"
    w.edit("copy")
    w.new_native()
    w.edit("paste")
    assert w.save_to(dest / "其他窗口.json")
    w.close_tab(w.tabs.currentIndex())
    w.open_path(dest / "其他窗口.json")
    copied = w.session.doc.root.children[0]
    assert not w.canvas.widgets[copied.id].pixmap().isNull()


def test_open_and_preview_never_execute_project(window, tmp_path, qtbot, monkeypatch):
    from designer.project.storage import Project

    w = window
    path = tmp_path / "预览.json"
    project = Project.plan(w.session.doc, path).commit()
    marker = tmp_path / "executed"
    prefix = f"from pathlib import Path\nPath({str(marker)!r}).touch()\n"
    project.app.write_text(prefix + project.app.read_text(encoding="utf-8"), encoding="utf-8")
    w.open_path(path)
    win = w.preview()
    assert win.size() == w.canvas.form.size()
    assert win.isVisible()
    win.close()
    qtbot.waitUntil(lambda: not w.previews)
    assert not marker.exists()
    seen = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.No)
    monkeypatch.setattr(w.runner, "start", lambda *args: seen.append(args))
    w.run()
    assert not marker.exists()
    assert not seen


def test_preview_run_and_stop_shortcuts(window, qtbot, tmp_path, monkeypatch):
    w = window
    assert w.save_to(tmp_path / "快捷键.json")
    w.activateWindow()
    w.canvas.setFocus()
    qtbot.waitUntil(w.isActiveWindow)
    QTest.keyClick(w.canvas, KEY.Key_F5)
    qtbot.waitUntil(lambda: len(w.previews) == 1)
    assert not w.runner.active
    w.previews[0].close()
    qtbot.waitUntil(lambda: not w.previews)
    w.activateWindow()
    w.canvas.setFocus()
    qtbot.waitUntil(w.isActiveWindow)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    QTest.keyClick(w.canvas, KEY.Key_F5, CTRL)
    qtbot.waitUntil(lambda: w.runner.active, timeout=1500)
    QTest.keyClick(w.canvas, KEY.Key_F5, Qt.KeyboardModifier.ShiftModifier)
    qtbot.waitUntil(lambda: not w.runner.active)
    assert "程序已停止" in w.console.toPlainText()

"""The workbench coordinates documents, panels and external processes."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QCursor, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
)

from designer import templates
from designer.canvas.surface import Workspace
from designer.components import CATALOG
from designer.core.document import DesignError, Document
from designer.core.presentation import render
from designer.core.session import Session
from designer.project.assets import resolve_assets
from designer.project.serialization import upgraded
from designer.project.storage import InterruptedSave, Project, design_path, recover
from designer.runtime.editors import PYCHARM, VSCODE, find_editor
from designer.runtime.integration import Editor, Runner, interpreter
from designer.runtime.python_env import BUILTIN, default_python, display_name, python_issue
from designer.ui import chrome, dialogs
from designer.ui.icons import icon
from designer.ui.python_dialog import PythonDialog
from designer.ui.theme import stylesheet, theme_for
from designer.ui.widgets import button

BUTTON = QMessageBox.StandardButton


class MainWindow(QMainWindow):
    def __init__(self, paths=(), port=None, settings=None, starter=True):
        super().__init__()
        self.settings = settings or QSettings("QtEasyDesigner", "Designer2")
        self.port = self.settings.value("port", 0, int) if port is None else port
        self.editor_kind = self.settings.value("editorKind", "")
        if port or self.editor_kind not in (PYCHARM, VSCODE):
            self.editor_kind = PYCHARM
            if (
                not self.port
                and not self.settings.value("editor")
                and not find_editor(PYCHARM)
                and find_editor(VSCODE)
            ):
                self.editor_kind = VSCODE
        self._temporary = None
        self._run_settings = None
        self.clipboard = []
        self.trusted = set()
        self.previews = []
        self.runner = Runner(self)
        self.editor = Editor(self)
        self.setWindowIcon(icon("logo"))
        self.resize(1380, 890)
        self.setMinimumSize(860, 560)
        self._rebuild_tree = True
        self._refresh = QTimer(self)
        self._refresh.setSingleShot(True)
        self._refresh.timeout.connect(self.update_panels)
        chrome.make_workspace(self)
        chrome.make_actions(self)
        self.refresh_editor()
        chrome.make_menus(self)
        chrome.make_toolbar(self)
        chrome.make_status(self)
        self.default_state = self.saveState(2)
        if self.settings.contains("geometry"):
            self.restoreGeometry(self.settings.value("geometry"))
        if self.settings.contains("layout"):
            self.restoreState(self.settings.value("layout"), 2)
        self._connect()
        self.apply_theme(self.settings.value("theme", "跟随系统"))
        QApplication.styleHints().colorSchemeChanged.connect(self.system_theme)
        for path in paths:
            self.guard(lambda path=path: self.open_path(path))
        if not self.tabs.count():
            if starter and not paths:
                self.new_login()
            else:
                self.new_blank()

    def _connect(self):
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.switch_tab)
        self.tree.message.connect(self.notify)
        self.tree.reveal.connect(self.reveal)
        self.tree.rename.connect(lambda i: self.inspector.edit("名称"))
        self.tree.context.connect(lambda: self.component_menu.popup(QCursor.pos()))
        self.toolbox.chosen.connect(self.choose_tool)
        self.toolbox.insert.connect(lambda qt: self.canvas.place(qt))
        self.inspector.jump.connect(lambda i, event: self.guard(lambda: self.jump(i, event)))
        self.inspector.functions = self.functions
        self.inspector.message.connect(self.notify)
        self.files.itemDoubleClicked.connect(
            lambda item: self.guard(lambda: self.open_path(item.data(Qt.ItemDataRole.UserRole)))
        )
        self.runner.output.connect(self.append_output)
        self.runner.running.connect(self.running)
        self.runner.recovered.connect(self.recovered)
        self.runner.environment_error.connect(
            lambda: self.notify("请查看运行输出，或点击「修复环境」。")
        )
        self.editor.status.connect(self.notify)
        self.editor.fallback.connect(lambda path, line: dialogs.editor_fallback(self, path, line))

    @property
    def page(self):
        return self.tabs.currentWidget()

    @property
    def session(self):
        return self.page.session

    @property
    def canvas(self):
        return self.page.canvas

    def guard(self, callback):
        try:
            return callback()
        except (DesignError, OSError, UnicodeError, ValueError) as exc:
            self.notify(str(exc))
            if dialogs.access_denied(exc):
                path = (
                    Path(exc.filename)
                    if exc.filename
                    else (self.canvas.directory if self.page else Path.home())
                )
                directory = path.parent if path.suffix in (".py", ".json", ".lock") else path
                if dialogs.folder_access(self, directory, str(exc)):
                    self.notify("目录已可访问，请重试刚才的操作。")
            else:
                QMessageBox.warning(self, "未完成操作", str(exc))
            return False

    def notify(self, message):
        self.message.setText(message)
        self.message.setToolTip(message)

    def new_blank(self):
        return self.add_page(Document.new(self.new_name("启动窗口")))

    def new_native(self):
        return self.add_page(Document.new(self.new_name("主窗口"), mode="原生"))

    def new_login(self):
        doc = templates.login()
        doc.root.name = self.new_name("登录窗口")
        page = self.add_page(doc)
        page.session.select([doc.root.children[-1].id])
        self.notify("登录窗口模板  ·  双击组件编辑事件，F5 预览")
        return page

    def new_name(self, base):
        names = {self.tabs.widget(i).session.doc.root.name for i in range(self.tabs.count())}
        name = base
        i = 2
        while name in names:
            name = f"{base}{i}"
            i += 1
        return name

    def add_page(self, doc, project=None):
        directory = project.path.parent if project else Path.cwd()
        resolve_assets(doc, directory)
        session = Session(doc)
        page = Workspace(session, directory)
        page.project = project
        c = page.canvas
        c.theme = self.theme
        c.show_grid = self.actions_by_key["grid"].isChecked()
        c.snap = self.actions_by_key["snap"].isChecked()
        c.grid_size = self.settings.value("gridSize", 8, int)
        c.continuous = self.actions_by_key["repeat"].isChecked()
        c.message.connect(self.notify)
        c.created.connect(self.toolbox.record)
        c.activated.connect(lambda i: self.guard(lambda: self.jump(i)))
        c.context.connect(self.component_menu.popup)
        c.zoom_changed.connect(self.update_status)
        session.changed.connect(self.document_changed)
        session.selection_changed.connect(self.selection_changed)
        session.view_changed.connect(self.document_changed)
        session.history.indexChanged.connect(self.update_status)
        session.history.cleanChanged.connect(self.update_status)
        index = self.tabs.addTab(page, icon("window", self.theme.accent), doc.root.name)
        close = button("关闭窗口", lambda: self.close_tab(self.tabs.indexOf(page)), size=19)
        close.setIcon(icon("close", self.theme.subtle))
        self.tabs.tabBar().setTabButton(index, self.tabs.tabBar().ButtonPosition.RightSide, close)
        self.tabs.setCurrentIndex(index)
        self.update_panels()
        c.setFocus()
        return page

    def open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "打开窗口设计",
            self.settings.value("lastDir", ""),
            "窗口设计 (*.json ui_*.py app_*.py bind_*.py)",
        )
        if path:
            return self.open_path(path)

    def open_path(self, path):
        path = design_path(path)
        for i in range(self.tabs.count()):
            page = self.tabs.widget(i)
            if page.project and page.project.path == path:
                self.tabs.setCurrentIndex(i)
                return page
        try:
            opened = dialogs.project_access(self, path.parent, lambda: Project.open(path))
        except InterruptedSave as exc:
            if (
                QMessageBox.question(self, "恢复工程", str(exc), BUTTON.Yes | BUTTON.No, BUTTON.No)
                != BUTTON.Yes
            ):
                return
            recover(path)
            opened = dialogs.project_access(self, path.parent, lambda: Project.open(path))
        if opened is None:
            return
        project, doc = opened
        page = self.add_page(doc, project)
        self.remember(path)
        self.notify(f"已打开 {path.name}  ·  {'兼容模式' if doc.version == 1 else doc.mode + '模式'}")
        return page

    def remember(self, path):
        items = self.settings.value("recentFiles", [], list)
        self.settings.setValue("recentFiles", [str(path)] + [p for p in items if p != str(path)][:9])
        self.settings.setValue("lastDir", str(path.parent))

    def refresh_recent(self):
        self.recent_menu.clear()
        for name in self.settings.value("recentFiles", [], list):
            action = self.recent_menu.addAction(name)
            action.triggered.connect(
                lambda checked, name=name: self.guard(lambda: self.open_path(name))
            )
        if self.recent_menu.isEmpty():
            self.recent_menu.addAction("暂无最近文件").setEnabled(False)

    def switch_tab(self, *args):
        if self.page:
            self.update_panels()
            self.update_files()
            self.notify(str(self.page.project.path) if self.page.project else "新窗口  ·  还没有保存")
            self.page.canvas.setFocus()

    def update_files(self):
        self.files.clear()
        if self.page and self.page.project:
            for path in sorted(self.page.project.path.parent.glob("*.json")):
                item = QListWidgetItem(icon("window", self.theme.muted), path.name)
                item.setData(Qt.ItemDataRole.UserRole, str(path))
                item.setToolTip(str(path))
                self.files.addItem(item)
                if path == self.page.project.path:
                    self.files.setCurrentItem(item)
        else:
            item = QListWidgetItem("保存后显示项目文件")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.files.addItem(item)

    def save(self):
        if not self.page.project:
            return self.save_as()
        return self.save_to(self.page.project.path)

    def save_as(self, upgrade=False):
        name = self.session.doc.root.name + ("新版" if upgrade else "") + ".json"
        folder = (
            self.page.project.path.parent
            if self.page.project
            else Path(self.settings.value("lastDir", ""))
        )
        path, _ = QFileDialog.getSaveFileName(
            self,
            "另存为新版工程" if upgrade else "保存窗口设计",
            str(folder / name),
            "窗口设计 (*.json)",
        )
        if not path:
            return False
        if not path.lower().endswith(".json"):
            path += ".json"
        return self.save_to(Path(path), upgrade)

    def upgrade(self):
        if self.session.doc.version == 1:
            return self.save_as(True)

    def save_to(self, path, upgrade=False):
        # A shortcut can fire while the property delegate still owns the focus.
        if not self.inspector.finish_edit():
            raise DesignError("当前属性输入无效，请修正后保存。")
        page = self.page
        path = design_path(path)
        if upgrade and page.project and path == page.project.path:
            raise DesignError("请为升级后的工程选择新名称，原文件将保留。")
        doc = upgraded(page.session.doc) if upgrade else page.session.doc
        plan = dialogs.project_access(
            self, path.parent, lambda: Project.plan(doc, path, page.project), write=True
        )
        if plan is None:
            return False
        if plan.notices and not dialogs.confirm_diff(self, plan):
            self.notify("已取消保存，未写入文件。")
            return False
        project = dialogs.project_access(
            self, path.parent, lambda: plan.commit(confirmed=True), write=True
        )
        if project is None:
            return False
        page.project = project
        page.canvas.directory = path.parent
        if page.python_override:
            self.settings.setValue(self.python_key(), page.python_override)
            page.python_override = ""
        if upgrade:
            page.session.history.clear()
            page.session.apply(doc, page.session.view.selected)
        else:
            page.canvas.rebuild()
        page.session.history.setClean()
        self.remember(path)
        self.update_files()
        self.update_panels()
        self.notify(f"已保存 {path.name}  ·  更新 {len(plan.changes)} 个文件")
        return True

    def confirm_close(self, page):
        if page is self.page and not self.inspector.finish_edit():
            return False
        if page.session.history.isClean():
            return True
        self.tabs.setCurrentWidget(page)
        choice = QMessageBox.question(
            self,
            "未保存的修改",
            f"是否保存「{page.session.doc.root.name}」？",
            BUTTON.Save | BUTTON.Discard | BUTTON.Cancel,
            BUTTON.Save,
        )
        return choice == BUTTON.Discard or (choice == BUTTON.Save and self.guard(self.save))

    def close_tab(self, index):
        page = self.tabs.widget(index)
        if page and self.confirm_close(page):
            self.tabs.removeTab(index)
            page.canvas.form.deleteLater()
            page.deleteLater()
            if self.tabs.count() == 0:
                self.new_blank()

    def closeEvent(self, event):
        if (
            self.runner.active
            and QMessageBox.question(
                self, "程序运行中", "停止运行并退出？", BUTTON.Yes | BUTTON.No, BUTTON.No
            )
            != BUTTON.Yes
        ):
            event.ignore()
            return
        for i in range(self.tabs.count()):
            if not self.confirm_close(self.tabs.widget(i)):
                event.ignore()
                return
        self.runner.stop()
        for window in list(self.previews):
            window.close()
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("layout", self.saveState(2))
        self.settings.sync()
        event.accept()

    def document_changed(self):
        # Refresh after delegate commit / drag dispatch returns to Qt.
        self._rebuild_tree = True
        self._refresh.start(0)

    def selection_changed(self):
        if self.page:
            self.tree.sync_selection()
            self._refresh.start(0)

    def update_panels(self):
        if not self.page:
            return
        self._refresh.stop()
        if self._rebuild_tree or self.tree.session is not self.session:
            self.tree.refresh(self.session)
            self._rebuild_tree = False
        self.inspector.session = self.session
        self.inspector.directory = self.canvas.directory
        self.inspector.refresh()
        self.update_status()

    def update_status(self, *args):
        if not self.page:
            return
        s = self.session
        project = self.page.project
        marker = "" if s.history.isClean() else " *"
        title = project.path.name if project else s.doc.root.name
        self.tabs.setTabText(self.tabs.currentIndex(), title + marker)
        self.tabs.setTabToolTip(self.tabs.currentIndex(), str(project.path) if project else "未保存")
        self.setWindowTitle(f"{title}{marker}  —  QtEasyDesigner")
        self.actions_by_key["undo"].setEnabled(s.history.canUndo())
        self.actions_by_key["redo"].setEnabled(s.history.canRedo())
        self.actions_by_key["upgrade"].setEnabled(s.doc.version == 1)
        self.actions_by_key["paste"].setEnabled(bool(self.clipboard))
        n = s.selected[0]
        if len(s.selected) > 1:
            text = f"已选 {len(s.selected)} 个组件"
        elif n.spec.visual:
            rect = self.canvas.widgets[n.id].geometry()
            text = f"{n.name}   ·   X {rect.x()}   Y {rect.y()}    {rect.width()} × {rect.height()}"
        else:
            text = n.name
        self.coords.setText(text + "     ")
        self.zoom_value.setText(f"{int(self.canvas.zoom * 100)}%")
        exe = self.executable()
        configured = self.configured_python()
        title = (
            display_name(exe)
            if exe == BUILTIN
            else ("Python " + sys.version.split()[0] if exe == sys.executable else Path(exe).name)
        )
        self.python.setText(title)
        tip = display_name(exe)
        if configured and exe != configured:
            tip = f"{python_issue(configured)}\n运行时将自动使用 {tip}。"
        self.python.setToolTip(tip + "\n点击检测、更换或修复 Python 环境")

    def choose_tool(self, qt):
        self.canvas.set_tool(qt)
        self.notify("在画布上单击或拖动绘制" + CATALOG[qt].name + "，按 Esc 取消")

    def cancel_tool(self):
        self.canvas.set_tool(None)
        self.canvas.rebuild()
        self.notify("选择工具")

    def edit(self, key):
        s = self.session
        if key in ("copy", "cut", "duplicate"):
            self.clipboard = s.top_selection()
            self.update_status()
            if key == "duplicate":
                parent = s.parents[self.clipboard[0].id].id if self.clipboard else None
                s.paste(self.clipboard, parent)
        if key == "paste":
            n = s.selected[0]
            parent = n.id if n.spec.container else s.parents[n.id].id
            s.paste(self.clipboard, parent)
        elif key in ("delete", "cut"):
            s.delete()
        elif key == "all":
            s.select(
                [
                    i
                    for i in s.nodes
                    if not s.inactive(i)
                    and not s.has_flag("hidden", i)
                    and not s.has_flag("locked", i)
                ]
            )

    def find_object(self):
        self.docks["objects"].show()
        self.object_search.setVisible(True)
        self.object_search.setFocus()
        self.object_search.selectAll()

    def reveal(self, i):
        if i in self.canvas.widgets:
            pt = self.canvas.screen_rect(self.canvas.rect_for(i)).center()
            self.page.ensureVisible(pt.x(), pt.y())

    def edit_title(self):
        self.update_panels()
        self.inspector.tabs.setCurrentIndex(0)
        self.inspector.filter.clear()
        key = next((k for k in ("标题", "内容") if k in self.inspector.rows), "名称")
        self.inspector.edit(key)

    def order(self, front):
        s = self.session
        i = s.view.selected[0]
        if i in s.parents:
            s.reparent(i, s.parents[i].id, None if front else 0)

    def layout_selection(self, key):
        self.session.layout(key)
        self.notify(f"「{self.session.selected[0].name}」  ·  {key}")

    def canvas_setting(self, name, value):
        key = {"show_grid": "grid", "snap": "snap", "continuous": "repeat"}[name]
        self.settings.setValue(key, value)
        for i in range(self.tabs.count()):
            c = self.tabs.widget(i).canvas
            setattr(c, name, value)
            c.update()

    def choose_grid(self):
        size, ok = QInputDialog.getInt(self, "画布网格", "间距 (px)", self.canvas.grid_size, 2, 100)
        if ok:
            self.settings.setValue("gridSize", size)
            for i in range(self.tabs.count()):
                c = self.tabs.widget(i).canvas
                c.grid_size = size
                c.update()

    def preview(self):
        if not self.inspector.finish_edit():
            return
        win, _ = render(self.session.doc.root, self.canvas.directory)
        # A transient dialog prevents tiling desktop managers from forcing a
        # preview to the size of the whole workbench. Keep the designer's QSS out.
        win.setWindowFlag(Qt.WindowType.Dialog, True)
        win.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        win.winId()
        win.windowHandle().setTransientParent(self.windowHandle())
        win.move(self.frameGeometry().center() - win.rect().center())
        self.previews.append(win)

        def release():
            if win in self.previews:
                self.previews.remove(win)
            if self.isVisible() and not self.previews:
                self.activateWindow()
                self.canvas.setFocus()

        win.destroyed.connect(release)
        win.show()
        self.notify("界面预览  ·  未执行业务代码")
        return win

    def functions(self):
        handlers = self.session.doc.handlers()
        if self.page.project:
            try:
                app = self.page.project.application()
                if app:
                    handlers.extend(name for name in app.methods if not name.startswith("_"))
            except (DesignError, OSError, UnicodeError):
                pass
        return sorted(set(handlers))

    def default_event(self):
        self.jump(self.session.view.selected[0])

    def jump(self, i, event=None):
        n = self.session.nodes[i]
        event = event or next(iter(n.spec.events), None)
        if not event:
            self.notify("该组件没有可绑定事件。")
            return
        name = n.events.get(event)
        if not name:
            name = n.name + event
            self.session.bind(i, event, name)
        self.open_editor(name)

    def refresh_editor(self):
        action = self.actions_by_key["editor"]
        action.setText(self.editor_kind)
        action.setToolTip(f"在 {self.editor_kind} 打开业务代码  F4")

    def editor_command(self):
        return self.settings.value("vscode" if self.editor_kind == VSCODE else "editor", "")

    def open_editor(self, name=""):
        # F4 must also work when the file contains incomplete Python syntax.
        if (name or not self.page.project or not self.page.project.app.exists()) and not self.save():
            return
        self.editor.open(
            self.page.project,
            name,
            port=self.port,
            command=self.editor_command(),
            kind=self.editor_kind,
        )

    def configure_editor(self):
        return dialogs.editor_settings(self)

    def configure_access(self):
        dialogs.folder_access(self, self.canvas.directory if self.page.project else Path.home())

    def python_key(self, directory=None):
        return "interpreters/" + str(directory or self.canvas.directory).replace("\\", "/").strip("/")

    def configured_python(self):
        if not self.page.project:
            return self.page.python_override
        path = self.settings.value(self.python_key(), "")
        return path if isinstance(path, str) else ""

    def executable(self):
        if not self.page.project and not self.page.python_override:
            return default_python()
        return interpreter(self.canvas.directory, self.configured_python())

    def configure_python(self):
        dialog = PythonDialog(self)
        accepted = dialog.exec()
        dialog.deleteLater()
        if not accepted:
            return False
        if self.page.project:
            self.settings.setValue(self.python_key(), dialog.executable)
        else:
            self.page.python_override = dialog.executable
        self.update_status()
        self.notify("运行环境已就绪  ·  " + dialog.info.summary)
        return True

    def recovered(self, entry, executable):
        # A check may finish after the user changed tabs or selected another interpreter.
        if self._run_settings is not None:
            key = self.python_key(entry.parent)
            if self.settings.value(key, "") == self._run_settings:
                self.settings.setValue(key, executable)
        elif self._temporary and self._run_page.python_override == self._run_override:
            self._run_page.python_override = executable
        if self._run_settings is not None:
            self.trusted.add((entry, executable))
        self.update_status()
        self.notify(f"{entry.name} 已自动切换到 {display_name(executable)}")

    def run(self):
        if self.runner.active:
            return
        if self.page.project:
            if not self.save():
                return
            entry = self.page.project.app
        else:
            if not self.inspector.finish_edit():
                raise DesignError("当前属性输入无效，请修正后运行。")
            # A new design has no user script. It can run before its first Save As.
            self._temporary = TemporaryDirectory(prefix="qted-run-", ignore_cleanup_errors=True)
            doc = self.session.doc
            path = Path(self._temporary.name) / (doc.root.name + ".json")
            try:
                entry = Project.plan(doc, path).commit().app
            except Exception:
                self.cleanup_run()
                raise
        configured = self.configured_python()
        exe = self.executable()
        if (self.page.project or exe != default_python()) and (entry, exe) not in self.trusted:
            choice = QMessageBox.question(
                self,
                "运行项目",
                f"运行将执行本地 Python 代码，请确认项目和解释器可信。\n\n{entry}\n{display_name(exe)}",
                BUTTON.Yes | BUTTON.No,
                BUTTON.No,
            )
            if choice != BUTTON.Yes:
                self.cleanup_run()
                return
            if self.page.project:
                self.trusted.add((entry, exe))
        self._run_settings = configured if self.page.project else None
        self._run_page = self.page
        self._run_override = self.page.python_override
        self.docks["output"].show()
        self.docks["output"].raise_()
        if self._temporary:
            self.append_output("临时运行 · 停止后清理临时文件，按保存可创建工程。\n")
        if configured and configured != exe:
            self.append_output(f"{python_issue(configured)}\n已自动切换到 {display_name(exe)}。\n")
            self.recovered(entry, exe)
        try:
            self.runner.start(exe, entry)
        except Exception:
            self.cleanup_run()
            raise

    def cleanup_run(self):
        if self._temporary:
            self._temporary.cleanup()
            self._temporary = None
        self._run_page = None

    def running(self, running):
        self.actions_by_key["run"].setVisible(not running)
        self.actions_by_key["stop"].setVisible(running)
        if not running:
            self.cleanup_run()

    def append_output(self, text):
        self.console.moveCursor(QTextCursor.MoveOperation.End)
        self.console.insertPlainText(text)
        self.console.ensureCursorVisible()

    def toggle_theme(self):
        self.apply_theme("浅色" if self.theme.dark else "深色")

    def system_theme(self):
        if self.settings.value("theme") == "跟随系统":
            self.apply_theme("跟随系统")

    def apply_theme(self, key):
        if key not in self.theme_entries:
            key = "跟随系统"
        self.theme_entries[key].setChecked(True)
        self.theme = theme_for(key)
        self.settings.setValue("theme", key)
        self.setStyleSheet(stylesheet(self.theme))
        chrome.recolor(self)
        self._rebuild_tree = True
        self.update_panels()
        self.update_files()

    def reset_panels(self):
        self.restoreState(self.default_state, 2)
        self.notify("已恢复默认面板布局")

    def help(self):
        QMessageBox.information(
            self,
            "快速入门",
            "在组件箱双击或拖入控件，单击后可在画布上拉出指定尺寸。\n"
            "按 Ctrl / ⌘ 多选，方向键微调，Shift 加速，Alt 暂停吸附。\n"
            "按空格拖动平移，Ctrl / ⌘ + 滚轮缩放，Ctrl / ⌘ + 0 适应画布。\n"
            "双击组件创建或跳转事件，F2 编辑标题，F4 打开 PyCharm 或 VS Code。\n"
            "F5 仅预览，Ctrl / ⌘ + R 或 Ctrl / ⌘ + F5 运行。Shift + F5 停止。\n"
            "组件树中的眼睛只影响画布，程序显示请修改「可视」。\n"
            "旧版工程使用「文件 → 另存为新版工程」保留原件。",
        )

    def about(self):
        QMessageBox.about(
            self, "关于 QtEasyDesigner", "QtEasyDesigner 2.0 Alpha 3\n中文 PySide6 可视化窗口设计器"
        )

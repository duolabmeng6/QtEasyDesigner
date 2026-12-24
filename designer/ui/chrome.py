"""Window chrome and shortcuts. All menu and toolbar invocations share actions."""

import sys

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMenu,
    QMenuBar,
    QPlainTextEdit,
    QSizePolicy,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from designer.panels.inspector import Inspector
from designer.panels.objects import ObjectTree
from designer.panels.toolbox import Toolbox
from designer.ui.icons import icon
from designer.ui.widgets import DockTitle, button, label, search

AREA = Qt.DockWidgetArea
SIDE = Qt.ToolButtonStyle.ToolButtonTextBesideIcon


def make_workspace(w):
    w.setDockNestingEnabled(True)
    w.setDockOptions(
        QMainWindow.DockOption.AnimatedDocks
        | QMainWindow.DockOption.AllowNestedDocks
        | QMainWindow.DockOption.AllowTabbedDocks
    )
    w.setCorner(Qt.Corner.BottomLeftCorner, AREA.LeftDockWidgetArea)
    w.setCorner(Qt.Corner.BottomRightCorner, AREA.RightDockWidgetArea)
    w.tabs = QTabWidget()
    w.tabs.setObjectName("documents")
    w.tabs.setDocumentMode(True)
    w.tabs.tabBar().setDrawBase(False)
    w.tabs.setMovable(True)
    w.tabs.setTabsClosable(False)
    w.tabs.setElideMode(Qt.TextElideMode.ElideRight)
    w.tabs.setUsesScrollButtons(True)
    w.tabs.setMinimumWidth(265)
    w.new_button = button("新建窗口", w.new_blank, size=30)
    corner = QWidget()
    corner.setObjectName("tabCorner")
    add = QHBoxLayout(corner)
    add.setContentsMargins(5, 4, 5, 4)
    add.addWidget(w.new_button)
    w.tabs.setCornerWidget(corner)
    w.setCentralWidget(w.tabs)

    w.docks = {}

    def dock(key, title, graphic, side, widget, minimum):
        box = QDockWidget(title, w)
        box.setObjectName(key)
        box.setTitleBarWidget(DockTitle(box, graphic))
        box.setMinimumSize(*minimum)
        box.setWidget(widget)
        w.addDockWidget(side, box)
        w.docks[key] = box
        return box

    w.toolbox = Toolbox(w.settings)
    w.files = QListWidget()
    w.files.setAlternatingRowColors(True)
    w.files.setToolTip("双击打开同一目录中的设计文件")
    w.tree = ObjectTree()
    w.inspector = Inspector()
    w.console = QPlainTextEdit()
    w.console.setObjectName("console")
    w.console.setReadOnly(True)
    w.console.setMaximumBlockCount(3000)
    tools = dock("toolbox", "组件箱", "grid", AREA.LeftDockWidgetArea, w.toolbox, (175, 150))
    files = dock("project", "项目文件", "open", AREA.LeftDockWidgetArea, w.files, (150, 100))
    object_panel = QWidget()
    object_panel.setObjectName("panel")
    stack = QVBoxLayout(object_panel)
    stack.setContentsMargins(0, 0, 0, 0)
    stack.setSpacing(1)
    w.object_search = search("查找组件名称或类型")
    w.object_search.hide()
    w.object_search.textChanged.connect(w.tree.filter)
    stack.addWidget(w.object_search)
    stack.addWidget(w.tree)
    tree = dock("objects", "组件树", "tree", AREA.RightDockWidgetArea, object_panel, (240, 120))

    def toggle_find():
        if w.object_search.isVisible():
            w.object_search.clear()
            w.object_search.hide()
        else:
            w.find_object()

    w.find_button = button("搜索组件树", toggle_find)
    tree.titleBarWidget().layout().insertWidget(3, w.find_button)
    inspector = dock(
        "inspector", "属性编辑器", "settings", AREA.RightDockWidgetArea, w.inspector, (250, 235)
    )
    output = dock("output", "运行输出", "terminal", AREA.BottomDockWidgetArea, w.console, (200, 100))
    environment = QToolButton()
    environment.setObjectName("plain")
    environment.setText("修复环境")
    environment.setToolTip("检测、配置或修复项目 Python 环境")
    environment.clicked.connect(w.configure_python)
    output.titleBarWidget().layout().insertWidget(3, environment)
    if sys.platform == "darwin":
        access = QToolButton()
        access.setObjectName("plain")
        access.setText("文件夹权限")
        access.clicked.connect(w.configure_access)
        output.titleBarWidget().layout().insertWidget(3, access)
    w.clear_button = button("清空输出", w.console.clear)
    output.titleBarWidget().layout().insertWidget(3, w.clear_button)
    w.splitDockWidget(tools, files, Qt.Orientation.Vertical)
    w.splitDockWidget(tree, inspector, Qt.Orientation.Vertical)
    w.resizeDocks([tools, tree], [220, 294], Qt.Orientation.Horizontal)
    w.resizeDocks([tree, inspector], [285, 510], Qt.Orientation.Vertical)
    w.resizeDocks([tools, files], [650, 130], Qt.Orientation.Vertical)
    w.resizeDocks([output], [155], Qt.Orientation.Vertical)
    output.hide()
    files.hide()


def make_actions(w):
    w.actions_by_key = {}
    w.graphics = {}

    def action(key, title, callback, graphic="", shortcut="", check=False):
        a = QAction(title, w)
        a.setObjectName(key)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
            a.setToolTip(f"{title}  {a.shortcut().toString(QKeySequence.SequenceFormat.NativeText)}")
        if check:
            a.setCheckable(True)
            a.toggled.connect(callback)
        else:
            a.triggered.connect(lambda: w.guard(callback))
        w.actions_by_key[key] = a
        if graphic:
            w.graphics[key] = graphic
        return a

    action("new", "新建空白窗口", w.new_blank, "new", "Ctrl+N")
    action("template", "新建登录窗口", w.new_login, "window")
    action("native", "新建原生 PySide6 窗口", w.new_native)
    action("open", "打开设计文件…", w.open_dialog, "open", "Ctrl+O")
    action("save", "保存", w.save, "save", "Ctrl+S")
    action("save_as", "另存为…", w.save_as, "", "Ctrl+Shift+S")
    action("upgrade", "另存为新版工程…", w.upgrade)
    action("close", "关闭当前窗口", lambda: w.close_tab(w.tabs.currentIndex()), "close", "Ctrl+W")
    action("quit", "退出", w.close, "", "Ctrl+Q")
    action("undo", "撤销", lambda: w.session.history.undo(), "undo", "Ctrl+Z")
    redo = action("redo", "重做", lambda: w.session.history.redo(), "redo", "Ctrl+Shift+Z")
    redo.setShortcuts([QKeySequence("Ctrl+Shift+Z"), QKeySequence("Ctrl+Y")])
    for key, title, shortcut in (
        ("copy", "复制", "Ctrl+C"),
        ("cut", "剪切", "Ctrl+X"),
        ("paste", "粘贴", "Ctrl+V"),
        ("delete", "删除", "Delete"),
        ("duplicate", "创建副本", "Ctrl+D"),
        ("all", "全选", "Ctrl+A"),
    ):
        action(
            key,
            title,
            lambda key=key: w.edit(key),
            key if key not in ("duplicate", "all") else "",
            shortcut,
        )
    action("find", "查找组件", w.find_object, "search", "Ctrl+F")
    action("rename", "重命名组件", lambda: w.inspector.edit("名称"))
    action("title", "编辑标题或内容", w.edit_title, "", "F2")
    action("event", "编辑默认事件", w.default_event, "event", "F6")
    action("add_page", "新增页面", lambda: w.session.add_page(), "add")
    action("front", "置于顶层", lambda: w.order(True))
    action("back", "置于底层", lambda: w.order(False))
    action("cursor", "选择工具", w.cancel_tool, "cursor", "Esc")
    action("preview", "预览", w.preview, "preview", "F5")
    run = action("run", "运行", w.run, "play", "Ctrl+F5")
    run.setShortcuts([QKeySequence("Ctrl+F5"), QKeySequence("Ctrl+R")])
    keys = " / ".join(key.toString(QKeySequence.SequenceFormat.NativeText) for key in run.shortcuts())
    run.setToolTip("运行  " + keys)
    action("stop", "停止", w.runner.stop, "stop", "Shift+F5")
    action("editor", "PyCharm", w.open_editor, "code", "F4")
    action("python", "Python 环境与修复…", w.configure_python)
    if sys.platform == "darwin":
        action("access", "项目文件夹权限…", w.configure_access)
    action("plugin", "代码编辑器…", w.configure_editor)
    action(
        "grid", "显示网格", lambda checked: w.canvas_setting("show_grid", checked), "grid", check=True
    )
    action("snap", "智能吸附", lambda checked: w.canvas_setting("snap", checked), "snap", check=True)
    action("repeat", "连续绘制", lambda checked: w.canvas_setting("continuous", checked), check=True)
    action("grid_size", "网格间距…", w.choose_grid)
    action("layout_reset", "恢复默认面板布局", w.reset_panels, "reset")
    action("fit", "适应画布", lambda: w.canvas.fit(), "fit", "Ctrl+0")
    action("zoom_in", "放大", lambda: w.canvas.set_zoom(w.canvas.zoom + 0.1), "add", "Ctrl+=")
    action("zoom_out", "缩小", lambda: w.canvas.set_zoom(w.canvas.zoom - 0.1), "minus", "Ctrl+-")
    action("theme", "切换深浅色", w.toggle_theme, "moon")
    action("help", "快捷键与快速入门", w.help, "", "F1")
    action("about", "关于 QtEasyDesigner", w.about)
    for key in (
        "左对齐",
        "水平居中",
        "右对齐",
        "顶对齐",
        "垂直居中",
        "底对齐",
        "等宽",
        "等高",
        "等尺寸",
        "水平分布",
        "垂直分布",
    ):
        action(key, key, lambda key=key: w.session.align(key))
    for key in ("自由布局", "水平布局", "垂直布局", "网格布局", "表单布局"):
        action(key, "解除布局" if key == "自由布局" else key, lambda key=key: w.layout_selection(key))
    for key, default in [("grid", True), ("snap", True), ("repeat", False)]:
        w.actions_by_key[key].setChecked(w.settings.value(key, default, bool))


def fill(menu, w, keys):
    for key in keys:
        if key == "-":
            menu.addSeparator()
        elif isinstance(key, QMenu):
            menu.addMenu(key)
        else:
            menu.addAction(w.actions_by_key[key])


def make_menus(w):
    header = QWidget()
    header.setObjectName("titlebar")
    bar = QHBoxLayout(header)
    bar.setContentsMargins(12, 4, 10, 4)
    bar.setSpacing(7)
    logo = QLabel()
    logo.setPixmap(icon("logo").pixmap(24, 24))
    bar.addWidget(logo)
    bar.addWidget(label("QtEasyDesigner", "brand"))
    bar.addWidget(label("2.0", "version"))
    bar.addSpacing(12)
    menu = QMenuBar()
    menu.setNativeMenuBar(False)
    bar.addWidget(menu, 1)
    w.theme_button = button("切换深浅色", w.toggle_theme, size=28)
    bar.addWidget(w.theme_button)
    w.setMenuWidget(header)
    w.recent_menu = QMenu("最近打开", w)
    w.recent_menu.aboutToShow.connect(w.refresh_recent)
    file_menu = menu.addMenu("文件")
    fill(
        file_menu,
        w,
        [
            "new",
            "template",
            "native",
            "-",
            "open",
            w.recent_menu,
            "-",
            "save",
            "save_as",
            "upgrade",
            "-",
            "close",
            "quit",
        ],
    )
    fill(
        menu.addMenu("编辑"),
        w,
        [
            "undo",
            "redo",
            "-",
            "cut",
            "copy",
            "paste",
            "duplicate",
            "delete",
            "all",
            "find",
            "-",
            "rename",
            "title",
            "event",
        ],
    )
    view = menu.addMenu("视图")
    for box in w.docks.values():
        view.addAction(box.toggleViewAction())
    fill(
        view,
        w,
        ["-", "layout_reset", "-", "grid", "snap", "grid_size", "-", "zoom_in", "zoom_out", "fit"],
    )
    w.align_menu = QMenu("对齐与分布", w)
    fill(
        w.align_menu,
        w,
        [
            "左对齐",
            "水平居中",
            "右对齐",
            "顶对齐",
            "垂直居中",
            "底对齐",
            "-",
            "等宽",
            "等高",
            "等尺寸",
            "-",
            "水平分布",
            "垂直分布",
        ],
    )
    w.layout_menu = QMenu("容器布局", w)
    fill(w.layout_menu, w, ["水平布局", "垂直布局", "网格布局", "表单布局", "-", "自由布局"])
    fill(
        menu.addMenu("设计"),
        w,
        ["cursor", "repeat", "-", "front", "back", "add_page", w.align_menu, w.layout_menu],
    )
    fill(menu.addMenu("运行"), w, ["preview", "run", "stop", "-", "editor"])
    settings = menu.addMenu("设置")
    fill(settings, w, ["python", "plugin"])
    if sys.platform == "darwin":
        settings.addAction(w.actions_by_key["access"])
    settings.addSeparator()
    group = QActionGroup(settings)
    w.theme_entries = {}
    for key in ("浅色", "深色", "跟随系统"):
        entry = settings.addAction(key)
        entry.setCheckable(True)
        group.addAction(entry)
        entry.triggered.connect(lambda checked, key=key: w.apply_theme(key))
        w.theme_entries[key] = entry
    fill(menu.addMenu("帮助"), w, ["help", "about"])
    w.component_menu = QMenu(w)
    fill(
        w.component_menu,
        w,
        [
            "event",
            "rename",
            "title",
            "-",
            "cut",
            "copy",
            "paste",
            "duplicate",
            "delete",
            "-",
            "front",
            "back",
            "add_page",
            w.align_menu,
            w.layout_menu,
        ],
    )


def make_toolbar(w):
    toolbar = QToolBar("设计工具", w)
    toolbar.setObjectName("toolbar")
    toolbar.setIconSize(QSize(18, 18))
    toolbar.setMovable(False)
    w.addToolBar(toolbar)
    a = w.actions_by_key
    for key in ("new", "open", "save", "-", "undo", "redo", "-", "cursor", "grid", "snap", "-"):
        if key == "-":
            toolbar.addSeparator()
        else:
            toolbar.addAction(a[key])
    w.popup_buttons = {}
    for title, graphic, popup in [("对齐", "align", w.align_menu), ("布局", "layout", w.layout_menu)]:
        b = QToolButton()
        b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        b.setMenu(popup)
        b.setText(title + "  ▾")
        b.setToolButtonStyle(SIDE)
        b.setIconSize(QSize(17, 17))
        toolbar.addWidget(b)
        w.popup_buttons[graphic] = b
    space = QWidget()
    space.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    toolbar.addWidget(space)
    for key, style in (
        ("editor", ""),
        ("preview", "preview"),
        ("run", "primary"),
        ("stop", "danger"),
    ):
        toolbar.addAction(a[key])
        btn = toolbar.widgetForAction(a[key])
        btn.setToolButtonStyle(SIDE)
        btn.setObjectName(style)
    a["stop"].setVisible(False)


def make_status(w):
    bar = w.statusBar()
    bar.setSizeGripEnabled(False)
    w.output_button = button("显示或隐藏输出", w.docks["output"].toggleViewAction().trigger)
    bar.addWidget(w.output_button)
    w.message = label("就绪")
    w.message.setMinimumWidth(40)
    w.message.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    bar.addWidget(w.message, 1)
    w.coords = label("")
    bar.addPermanentWidget(w.coords)
    w.zoom_out = button("缩小", w.actions_by_key["zoom_out"].trigger)
    w.zoom_in = button("放大", w.actions_by_key["zoom_in"].trigger)
    w.zoom_fit = button("适应画布", w.actions_by_key["fit"].trigger)
    w.zoom_value = QToolButton()
    w.zoom_value.setToolTip("重置为 100%")
    w.zoom_value.setObjectName("plain")
    w.zoom_value.setFixedWidth(54)
    w.zoom_value.clicked.connect(lambda: w.canvas.set_zoom(1))
    for widget in (w.zoom_out, w.zoom_value, w.zoom_in, w.zoom_fit):
        bar.addPermanentWidget(widget)
    w.python = QToolButton()
    w.python.setObjectName("plain")
    w.python.clicked.connect(w.configure_python)
    w.python.setToolButtonStyle(SIDE)
    bar.addPermanentWidget(w.python)


def recolor(w):
    t = w.theme
    for key, graphic in w.graphics.items():
        color = {"run": "#ffffff", "stop": t.danger, "preview": t.accent}.get(key, t.muted)
        if key == "theme" and t.dark:
            graphic = "sun"
        w.actions_by_key[key].setIcon(icon(graphic, color, key in ("run", "stop")))
    for dock in w.docks.values():
        dock.titleBarWidget().recolor(t)
    for graphic, btn in w.popup_buttons.items():
        btn.setIcon(icon(graphic, t.muted))
    w.new_button.setIcon(icon("add", t.muted))
    w.theme_button.setIcon(icon("sun" if t.dark else "moon", t.muted))
    w.find_button.setIcon(icon("search", t.subtle))
    w.clear_button.setIcon(icon("delete", t.subtle))
    w.output_button.setIcon(icon("terminal", t.muted))
    w.python.setIcon(icon("code", t.muted))
    w.zoom_in.setIcon(icon("add", t.muted))
    w.zoom_out.setIcon(icon("minus", t.muted))
    w.zoom_fit.setIcon(icon("fit", t.muted))
    w.inspector.reset.setIcon(icon("reset", t.muted))
    w.inspector.theme = w.tree.theme = w.toolbox.theme = t
    w.toolbox.refresh()
    for i in range(w.tabs.count()):
        w.tabs.setTabIcon(i, icon("window", t.accent))
        close = w.tabs.tabBar().tabButton(i, w.tabs.tabBar().ButtonPosition.RightSide)
        if close:
            close.setIcon(icon("close", t.subtle))
        canvas = w.tabs.widget(i).canvas
        canvas.theme = t
        canvas.update()

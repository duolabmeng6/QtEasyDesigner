from pathlib import Path

from PySide6.QtCore import QDate, QSignalBlocker, QSize, Qt, QTime, QTimer, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QColorDialog,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFontDialog,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QStyledItemDelegate,
    QTabBar,
    QTimeEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from designer.components import APPEARANCE, GEOMETRY, LAYOUT, LIMITS, PAGED, Property
from designer.core.document import DesignError
from designer.ui.icons import icon
from designer.ui.theme import LIGHT
from designer.ui.widgets import ChoiceBox, button, label, search

ROLE = Qt.ItemDataRole.UserRole
SPECIAL = {"color", "font", "file", "long"}
NAME = Property("", description="组件的 Python 对象名，全窗口唯一。修改名称不会更改显示标题。")


class ValueDelegate(QStyledItemDelegate):
    """Use typed editors; no free text for flags, integer bounds or enum choices."""

    def __init__(self, inspector):
        super().__init__(inspector.tree)
        self.inspector = inspector

    def createEditor(self, parent, option, index):
        data = index.data(ROLE)
        if not data:
            return None
        _, spec, _ = data
        if spec.kind in ("int", "float"):
            edit = QSpinBox(parent) if spec.kind == "int" else QDoubleSpinBox(parent)
            if spec.kind == "float":
                edit.setDecimals(self.inspector.session.selected[0].props["小数位"])
            edit.setRange(spec.minimum, spec.maximum)
            edit.setFrame(False)
        elif spec.kind == "date":
            edit = QDateEdit(parent)
            edit.setCalendarPopup(True)
            edit.setDisplayFormat("yyyy-MM-dd")
        elif spec.kind == "time":
            edit = QTimeEdit(parent)
            edit.setDisplayFormat("HH:mm:ss")
        elif spec.kind in ("choice", "event"):
            edit = ChoiceBox(parent)
            if spec.kind == "event":
                edit.setEditable(True)
                edit.addItems(["", *self.inspector.functions()])
            else:
                edit.addItems(spec.options)
            edit.activated.connect(lambda: self.finish(edit))
        elif spec.kind == "text":
            edit = QLineEdit(parent)
        else:
            return None
        edit.setObjectName("propertyEditor")
        return edit

    def finish(self, editor):
        self.commitData.emit(editor)
        self.closeEditor.emit(editor)

    def setEditorData(self, editor, index):
        _, spec, value = index.data(ROLE)
        if spec.kind == "date":
            editor.setDate(QDate.fromString(value or spec.default, "yyyy-MM-dd"))
        elif spec.kind == "time":
            editor.setTime(QTime.fromString(value or spec.default, "HH:mm:ss"))
        elif spec.kind in ("int", "float"):
            editor.setValue(spec.default if value is None else value)
        elif spec.kind in ("choice", "event"):
            editor.setCurrentText(value or "")
        else:
            editor.setText(value or "")
        # A mixed selection starts with a placeholder. Focus changes alone
        # must not apply its empty text or default number to every widget.
        if value is None:
            editor.setProperty("touched", False)
            if isinstance(editor, QComboBox):
                changed = editor.activated
            elif isinstance(editor, QLineEdit):
                changed = editor.textEdited
            elif isinstance(editor, QDateEdit):
                changed = editor.dateChanged
            elif isinstance(editor, QTimeEdit):
                changed = editor.timeChanged
            else:
                changed = editor.valueChanged
            changed.connect(lambda: editor.setProperty("touched", True))
        if hasattr(editor, "selectAll"):
            editor.selectAll()

    def setModelData(self, editor, model, index):
        data = index.data(ROLE)
        if not data:
            return
        key, spec, old = data
        if old is None and not editor.property("touched"):
            return
        if spec.kind in ("int", "float"):
            value = editor.value()
        elif spec.kind in ("date", "time"):
            value = editor.text()
        elif spec.kind in ("choice", "event"):
            value = editor.currentText()
        else:
            value = editor.text()
        if value != old:
            self.inspector.commit(key, spec, value)


class Inspector(QWidget):
    message = Signal(str)
    jump = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setObjectName("inspector")
        self.theme = LIGHT
        self.session = None
        self.edit_ok = True
        self.directory = Path(".")
        self.functions = list
        self.rows = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(12, 8, 10, 7)
        self.name = label("", "title")
        self.type_label = label("", "secondary")
        self.name.setMinimumWidth(24)
        self.name.setMaximumWidth(190)
        top.addWidget(self.name, 1)
        top.addWidget(self.type_label)
        layout.addLayout(top)
        self.tabs = QTabBar()
        self.tabs.setExpanding(True)
        self.tabs.setDrawBase(False)
        for title in ("属性", "事件", "样式"):
            self.tabs.addTab(title)
        layout.addWidget(self.tabs)
        line = QHBoxLayout()
        line.setContentsMargins(10, 8, 10, 7)
        self.filter = search("搜索属性")
        line.addWidget(self.filter)
        self.reset = button("将当前属性恢复为默认值", self.reset_value)
        line.addWidget(self.reset)
        layout.addLayout(line)
        self.tree = QTreeWidget()
        self.tree.setObjectName("properties")
        self.tree.setColumnCount(3)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.tree.setColumnWidth(2, 32)
        self.tree.setColumnHidden(2, True)
        self.tree.setHeaderHidden(True)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.tree.setColumnWidth(0, 110)
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(12)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.EditKeyPressed)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.delegate = ValueDelegate(self)
        self.tree.setItemDelegate(self.delegate)
        layout.addWidget(self.tree, 1)
        self.help = label("", "footnote")
        self.help.setWordWrap(True)
        self.help.setContentsMargins(12, 7, 10, 7)
        self.help.setMaximumHeight(66)
        layout.addWidget(self.help)
        self.tabs.currentChanged.connect(self.page)
        self.filter.textChanged.connect(self.refresh)
        self.tree.itemClicked.connect(self.click)
        self.tree.itemDoubleClicked.connect(self.double)
        self.tree.currentItemChanged.connect(self.describe)
        self.tree.itemExpanded.connect(lambda item: item.setIcon(0, icon("down", self.theme.muted)))
        self.tree.itemCollapsed.connect(lambda item: item.setIcon(0, icon("right", self.theme.muted)))

    def page(self):
        self.filter.setPlaceholderText(("搜索属性", "搜索事件", "搜索样式")[self.tabs.currentIndex()])
        self.filter.clear()
        self.refresh()

    def refresh(self):
        s = self.session
        t = self.theme
        scroll = self.tree.verticalScrollBar().value()
        previous = self.tree.currentItem()
        current = previous.text(0) if previous else None
        closed = {
            self.tree.topLevelItem(i).text(0)
            for i in range(self.tree.topLevelItemCount())
            if not self.tree.topLevelItem(i).isExpanded()
        }
        with QSignalBlocker(self.tree):
            self.rows.clear()
            self.tree.clear()
            self.help.setText("")
            self.name.setText("")
            self.type_label.setText("")
            if not s:
                return
            n = s.selected[0]
            single = len(s.selected) == 1
            self.name.setText(n.name if single else f"已选择 {len(s.selected)} 个组件")
            self.name.setToolTip(self.name.text())
            self.type_label.setText(n.qt if single else "共有属性")
            for i, graphic in enumerate(("settings", "event", "style")):
                self.tabs.setTabIcon(
                    i, icon(graphic, t.accent if self.tabs.currentIndex() == i else t.muted)
                )
            sections = {}
            page = self.tabs.currentIndex()
            self.tree.setColumnHidden(2, page != 1)
            if page == 1:
                if single:
                    for event, signal in n.spec.events.items():
                        spec = Property(
                            "",
                            kind="event",
                            description=f"{signal or '窗口初始化完成'} · 单击右侧箭头创建或跳转，清空可解除绑定。",
                        )
                        sections.setdefault("组件事件", []).append(
                            (event, spec, n.events.get(event, ""))
                        )
                if not sections:
                    self.help.setText("请选择一个支持事件的组件。")
            else:
                if single and page == 0:
                    sections["基础属性"] = [("名称", NAME, n.name)]
                for key, spec in n.spec.properties.items():
                    if (key in APPEARANCE) != (page == 2):
                        continue
                    if not all(x.spec.properties.get(key) == spec for x in s.selected):
                        continue
                    if key == "页标题" and not all(
                        x.id in s.parents and s.parents[x.id].qt == "QTabWidget" for x in s.selected
                    ):
                        continue
                    if key == "可视" and any(
                        x.id in s.parents and s.parents[x.id].qt in PAGED for x in s.selected
                    ):
                        continue
                    if key in LAYOUT and key != "布局" and not n.managed:
                        continue
                    if key == "网格列数" and n.props["布局"] != "网格布局":
                        continue
                    if key in GEOMETRY:
                        section = "位置与尺寸"
                    elif key in LIMITS:
                        if n.qt == "QMainWindow" and n.props["固定大小"]:
                            continue
                        if key == "伸缩比例" and not all(
                            x.id in s.parents
                            and s.parents[x.id].props.get("布局") in ("水平布局", "垂直布局")
                            for x in s.selected
                        ):
                            continue
                        section = "尺寸限制"
                    elif key in APPEARANCE:
                        section = "外观"
                    elif key in LAYOUT:
                        section = "容器布局"
                    else:
                        section = "基础属性"
                    values = [x.props[key] for x in s.selected]
                    value = values[0] if all(x == values[0] for x in values) else None
                    sections.setdefault(section, []).append((key, spec, value))
            query = self.filter.text().strip().casefold()
            locked = any(s.has_flag("locked", x.id) for x in s.selected)
            for section, fields in sections.items():
                fields = [
                    entry for entry in fields if query in (entry[0] + entry[1].method).casefold()
                ]
                if not fields:
                    continue
                parent = QTreeWidgetItem(self.tree, [section])
                parent.setFirstColumnSpanned(True)
                parent.setBackground(0, QColor(t.field))
                parent.setForeground(0, QColor(t.muted))
                parent.setIcon(0, icon("down" if section not in closed else "right", t.muted))
                parent.setSizeHint(0, QSize(0, 29))
                font = parent.font(0)
                font.setBold(True)
                font.setPixelSize(12)
                parent.setFont(0, font)
                for key, spec, value in fields:
                    item = self.make_row(parent, key, spec, value)
                    managed = key in GEOMETRY and any(
                        x.id in s.parents and s.parents[x.id].managed for x in s.selected
                    )
                    if locked or managed:
                        item.setDisabled(True)
                        item.setToolTip(0, "组件已锁定" if locked else "位置和尺寸由父布局管理")
                parent.setExpanded(section not in closed or bool(query))
            if current in self.rows:
                self.tree.setCurrentItem(self.rows[current])
            self.tree.verticalScrollBar().setValue(scroll)
        self.describe(self.tree.currentItem())

    def make_row(self, parent, key, spec, value):
        t = self.theme
        item = QTreeWidgetItem(parent, [key])
        self.rows[key] = item
        item.setSizeHint(0, QSize(0, 29))
        item.setData(1, ROLE, (key, spec, value))
        item.setForeground(0, QColor(t.muted))
        if value is None:
            item.setText(1, "多个值")
        elif spec.kind == "bool":
            item.setIcon(1, icon("check" if value else "box", t.accent if value else t.subtle))
            item.setText(1, "是" if value else "否")
        elif spec.kind == "event":
            item.setIcon(2, icon("jump" if value else "add", t.accent))
            item.setToolTip(2, "跳转到事件方法" if value else "创建并打开事件方法")
            item.setText(1, value or "选择或输入函数")
            item.setForeground(1, QColor(t.accent if value else t.subtle))
        elif spec.kind == "font" and value:
            f = QFont()
            f.fromString(value)
            item.setText(1, f"{f.family()} {f.pointSize()}")
        else:
            item.setText(
                1, str(value).replace("\n", " / ") or ("选择…" if spec.kind in SPECIAL else "")
            )
        if spec.kind == "color" and value:
            item.setForeground(1, QColor(value))
        if spec.kind in ("choice", "int", "float", "date", "time", "text", "event"):
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
        if value != spec.default and key != "名称":
            font = item.font(1)
            font.setWeight(QFont.Weight.DemiBold)
            item.setFont(1, font)
        item.setToolTip(1, str(value if value is not None else "多个值"))
        return item

    def describe(self, item=None):
        data = item and item.data(1, ROLE)
        self.reset.setEnabled(bool(data and data[0] != "名称" and not item.isDisabled()))
        if data:
            key, spec, _ = data
            text = spec.description or (f"{key}  ·  {spec.method}" if spec.method else key)
            if item.isDisabled():
                text = item.toolTip(0)
            self.help.setText(text)
        elif self.rows:
            self.help.setText("单击右栏编辑，选中属性后可恢复默认值。")

    def finish_edit(self):
        self.edit_ok = True
        if self.tree.state() == QAbstractItemView.State.EditingState:
            self.tree.setFocus()
        return self.edit_ok

    def commit(self, key, spec, value, *, reset=False):
        s = self.session
        try:
            if spec.kind == "event":
                s.bind(s.view.selected[0], key, value.strip())
            else:
                s.set_property(key, value, reset=reset)
        except DesignError as exc:
            self.edit_ok = False
            self.message.emit(str(exc))
            QTimer.singleShot(0, self.refresh)

    def reset_value(self):
        item = self.tree.currentItem()
        if item and not item.isDisabled() and item.data(1, ROLE):
            key, spec, _ = item.data(1, ROLE)
            if key != "名称":
                self.commit(key, spec, spec.default, reset=True)

    def click(self, item, col):
        if not item.parent():
            item.setExpanded(not item.isExpanded())
            return
        if item.isDisabled():
            return
        key, spec, value = item.data(1, ROLE)
        if col == 2 and spec.kind == "event":
            self.jump.emit(self.session.view.selected[0], key)
            return
        if col != 1:
            return
        if spec.kind == "bool":
            self.commit(key, spec, not value)
        elif spec.kind in SPECIAL:
            self.special(key, spec, value or "")
        else:
            self.tree.editItem(item, 1)

    def double(self, item, col):
        if col == 0 and item.parent() and not item.isDisabled() and self.tabs.currentIndex() == 1:
            self.jump.emit(self.session.view.selected[0], item.text(0))

    def edit(self, key):
        self.tabs.setCurrentIndex(0)
        self.filter.clear()
        if key in self.rows:
            item = self.rows[key]
            item.parent().setExpanded(True)
            self.tree.setCurrentItem(item, 1)
            self.tree.editItem(item, 1)

    def special(self, key, spec, value):
        if spec.kind == "color":
            color = QColorDialog.getColor(QColor(value or "#ffffff"), self, key)
            if not color.isValid():
                return
            value = color.name()
        elif spec.kind == "font":
            f = QFont()
            if value:
                f.fromString(value)
            ok, font = QFontDialog.getFont(f, self, key)
            if not ok:
                return
            value = font.toString()
        elif spec.kind == "file":
            file, _ = QFileDialog.getOpenFileName(
                self, key, str(self.directory), "图片 (*.png *.svg *.jpg *.jpeg *.ico *.webp *.bmp)"
            )
            if not file:
                return
            value = file
        else:
            dialog = QDialog(self)
            dialog.setWindowTitle("编辑" + key)
            dialog.resize(480, 320)
            layout = QVBoxLayout(dialog)
            if spec.description:
                layout.addWidget(label(spec.description, "secondary"))
            edit = QPlainTextEdit(value)
            layout.addWidget(edit)
            actions = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
            )
            actions.accepted.connect(dialog.accept)
            actions.rejected.connect(dialog.reject)
            layout.addWidget(actions)
            if not dialog.exec():
                return
            value = edit.toPlainText()
        self.commit(key, spec, value)

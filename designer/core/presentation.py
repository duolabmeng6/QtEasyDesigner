"""Qt configuration shared by the live form and standalone Python export.

Only catalog-defined methods and symbolic constants may be emitted. User text is
always a literal. Preview never imports project modules or evaluates Python.
"""

from dataclasses import dataclass
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from designer.components import LIMITS, MANAGED, PAGED
from designer.core.document import Node


@dataclass(frozen=True)
class QtValue:
    # A Qt constructor or constant, described without any project source text.
    symbol: str
    args: tuple | None = None

    def value(self, directory):
        module, *names = self.symbol.split(".")
        obj = {"QtCore": QtCore, "QtGui": QtGui, "QtWidgets": QtWidgets}[module]
        for attr in names:
            obj = getattr(obj, attr)
        if self.args is None:
            return obj
        return obj(*(resolve(x, directory) for x in self.args))

    def source(self):
        if self.args is None:
            return self.symbol
        return f"{self.symbol}({arguments(self.args)})"


@dataclass(frozen=True)
class Asset:
    path: str

    def value(self, directory):
        return str(directory / self.path)

    def source(self):
        return f"str(Path(__file__).resolve().parent / {self.path!r})"


@dataclass(frozen=True)
class Alignment:
    horizontal: str

    def value(self, directory):
        flags = QtCore.Qt.AlignmentFlag
        return flags.AlignVCenter | getattr(flags, self.horizontal)

    def source(self):
        return f"QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.{self.horizontal}"


def resolve(value, directory: Path):
    return value.value(directory) if isinstance(value, (QtValue, Asset, Alignment)) else value


def arguments(values):
    return ", ".join(
        v.source() if isinstance(v, (QtValue, Asset, Alignment)) else repr(v) for v in values
    )


def operations(n: Node):
    """Yield widget calls, excluding geometry, parenting, layout and timers."""
    # Unknown fields must round-trip without becoming calls on unrelated widget types.
    p = {k: n.props[k] for k in n.spec.properties}
    yield "setObjectName", (n.name,)
    for key, spec in n.spec.properties.items():
        if key in ("可视", "样式表", "当前索引") or not spec.method:
            continue
        value = p[key]
        # Only omit toolkit defaults that are shared across all widget types.
        if key in LIMITS and p.get("固定大小"):
            continue
        if (key in LIMITS or key == "禁用") and value == spec.default:
            continue
        if value != "":
            yield spec.method, (value,)
    if not p.get("显示微调按钮", True):
        yield "setButtonSymbols", (QtValue("QtWidgets.QAbstractSpinBox.ButtonSymbols.NoButtons"),)
    if p.get("密码模式"):
        yield "setEchoMode", (QtValue("QtWidgets.QLineEdit.EchoMode.Password"),)
    if p.get("快捷键"):
        yield "setKeySequence", (QtValue("QtGui.QKeySequence", (p["快捷键"],)),)
    if p.get("默认今天"):
        yield "setDate", (QtValue("QtCore.QDate.currentDate", ()),)
    elif "日期" in p:
        yield "setDate", (QtValue("QtCore.QDate", tuple(map(int, p["日期"].split("-")))),)
    if "时间" in p:
        yield "setTime", (QtValue("QtCore.QTime", tuple(map(int, p["时间"].split(":")))),)
    if n.qt == "QFrame":
        shape = "HLine" if p["方向"] == "水平" else "VLine"
        yield "setFrameShape", (QtValue("QtWidgets.QFrame.Shape." + shape),)
        yield "setFrameShadow", (QtValue("QtWidgets.QFrame.Shadow.Sunken"),)
    elif "方向" in p:
        direction = "Horizontal" if p["方向"] == "水平" else "Vertical"
        yield "setOrientation", (QtValue(f"QtCore.Qt.Orientation.{direction}"),)
    if "对齐方式" in p:
        align = {"居左": "AlignLeft", "居中": "AlignHCenter", "居右": "AlignRight"}[p["对齐方式"]]
        yield "setAlignment", (Alignment(align),)
    if "表头" in p:
        columns = p["表头"].splitlines()
        yield "setColumnCount", (len(columns),)
        yield (
            ("setHeaderLabels" if n.qt == "QTreeWidget" else "setHorizontalHeaderLabels"),
            (columns,),
        )
    if "单元格" in p:
        yield from table_operations(p)
        for row, line in enumerate(p["单元格"].splitlines()):
            for col, value in enumerate(line.split("\t")):
                yield "setItem", (row, col, QtValue("QtWidgets.QTableWidgetItem", (value,)))
    if "列表项" in p:
        items = p["列表项"].splitlines()
        if n.qt == "QTreeWidget":
            for text in items:
                yield "addTopLevelItem", (QtValue("QtWidgets.QTreeWidgetItem", ([text],)),)
        else:
            yield "addItems", (items,)
            if n.qt == "QComboBox":
                yield "setCurrentIndex", (p["当前索引"],)
    if p.get("图标"):
        method = "setWindowIcon" if n.qt == "QMainWindow" else "setIcon"
        yield method, (QtValue("QtGui.QIcon", (Asset(p["图标"]),)),)
        if "图标尺寸" in p:
            yield "setIconSize", (QtValue("QtCore.QSize", (p["图标尺寸"],) * 2),)
    if p.get("图片"):
        yield "setPixmap", (QtValue("QtGui.QPixmap", (Asset(p["图片"]),)),)
    style = ""
    for key, css in [("背景颜色", "background-color"), ("文字颜色", "color")]:
        if p.get(key):
            style += f"{css}: {p[key]}; "
    if style or p.get("样式表"):
        custom = p.get("样式表", "")
        if style and ("{" in custom or n.spec.container):
            if "{" not in custom:
                style += custom
                custom = ""
            style = f"{n.qt}#{n.name} {{ {style} }}\n"
        yield "setStyleSheet", (style + custom,)


def table_operations(p):
    view = "QtWidgets.QAbstractItemView."
    if p["只读"]:
        yield "setEditTriggers", (QtValue(view + "EditTrigger.NoEditTriggers"),)
    if p["整行选择"]:
        yield "setSelectionBehavior", (QtValue(view + "SelectionBehavior.SelectRows"),)
    if p["单选"]:
        yield "setSelectionMode", (QtValue(view + "SelectionMode.SingleSelection"),)
    if p["交替行色"]:
        yield "setAlternatingRowColors", (True,)
    if not p["显示网格"]:
        yield "setShowGrid", (False,)
    if not p["显示行号"]:
        yield "verticalHeader().setVisible", (False,)
    if p["行高"]:
        yield "verticalHeader().setDefaultSectionSize", (p["行高"],)
    mode = p["列宽模式"]
    if mode == "末列填满":
        yield "horizontalHeader().setStretchLastSection", (True,)
    elif mode in ("均分宽度", "适应内容"):
        resize = "Stretch" if mode == "均分宽度" else "ResizeToContents"
        yield (
            "horizontalHeader().setSectionResizeMode",
            (QtValue("QtWidgets.QHeaderView.ResizeMode." + resize),),
        )


LAYOUT_CLASSES = {
    "水平布局": "QHBoxLayout",
    "垂直布局": "QVBoxLayout",
    "网格布局": "QGridLayout",
    "表单布局": "QFormLayout",
}


def attachment(parent, child):
    if parent.qt == "QTabWidget":
        return "addTab", (child.props["页标题"] or child.name,)
    if parent.qt == "QScrollArea":
        return "setWidget", ()
    return "addWidget", ()


def layout_positions(parent):
    for index, child in enumerate(parent.visual_children()):
        match parent.props["布局"]:
            case "网格布局":
                yield child, divmod(index, parent.props["网格列数"])
            case "表单布局":
                role = "FieldRole" if index % 2 else "LabelRole"
                yield child, (index // 2, QtValue("QtWidgets.QFormLayout.ItemRole." + role))
            case _:
                yield child, (child.props["伸缩比例"],)


def render(root, directory=Path("."), *, design=False, hidden=frozenset()):
    """Create a detached form. Event handlers and timer activation are deliberately absent."""
    window = QtWidgets.QMainWindow()
    surface = QtWidgets.QWidget(window)
    surface.setObjectName("centralwidget")
    window.setCentralWidget(surface)
    objects = {root.id: surface}

    def visit(node, widget):
        if not node.spec.visual:
            return
        for method, args in operations(node):
            target = widget
            if method.startswith("horizontalHeader()."):
                target, method = widget.horizontalHeader(), method.removeprefix("horizontalHeader().")
            elif method.startswith("verticalHeader()."):
                target, method = widget.verticalHeader(), method.removeprefix("verticalHeader().")
            getattr(target, method)(*(resolve(value, directory) for value in args))
        if node.props["字体"]:
            font = QtGui.QFont()
            if font.fromString(node.props["字体"]):
                widget.setFont(font)
        parent = surface if node is root else widget
        for child in node.visual_children():
            obj = getattr(QtWidgets, child.qt)(parent)
            objects[child.id] = obj
            obj.setGeometry(*child.rect)
            visit(child, obj)
            if node.qt in MANAGED:
                method, args = attachment(node, child)
                getattr(parent, method)(obj, *args)
            if node.qt not in PAGED:
                obj.setVisible(child.id not in hidden if design else child.props["可视"])
        if node.qt in PAGED:
            parent.setCurrentIndex(node.props["当前页"])
        elif node.managed and node.qt not in MANAGED:
            layout = getattr(QtWidgets, LAYOUT_CLASSES[node.props["布局"]])(parent)
            layout.setContentsMargins(*[node.props["边距"]] * 4)
            layout.setSpacing(node.props["间距"])
            for child, position in layout_positions(node):
                obj = objects[child.id]
                args = tuple(resolve(v, directory) for v in position)
                if node.props["布局"] == "表单布局":
                    layout.setWidget(*args, obj)
                else:
                    layout.addWidget(obj, *args)
            layout.activate()

    visit(root, window)
    if root.props["固定大小"] and not design:
        window.setFixedSize(*root.rect[2:])
    else:
        window.resize(*root.rect[2:])
    window.ensurePolished()
    window.layout().activate()
    return window, objects

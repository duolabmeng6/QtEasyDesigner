"""Generate plain, standalone PySide6 source. No dependency on the designer at runtime."""

import ast
import textwrap
from hashlib import sha256

from designer.codegen.source import Application, parsed
from designer.components import MANAGED, PAGED
from designer.core.document import DesignError, Document, identifier
from designer.core.presentation import (
    LAYOUT_CLASSES,
    arguments,
    attachment,
    layout_positions,
    operations,
)

HEADER = "# QtEasyDesigner · 自动生成，请在设计器中编辑 · "


def generated(code):
    body = code.encode()
    return (HEADER + sha256(body).hexdigest() + "\n").encode() + body


def unmodified(data: bytes):
    header, _, body = data.partition(b"\n")
    return header == (HEADER + sha256(body).hexdigest()).encode()


def ui_source(doc):
    lines = [
        "from pathlib import Path",
        "from PySide6 import QtCore, QtGui, QtWidgets",
        "",
        "",
        "class Ui_MainWindow:",
        "    def setupUi(self, MainWindow):",
    ]

    def emit(s):
        lines.append("        " + s)

    def visit(n, target):
        for method, args in operations(n):
            emit(f"{target}.{method}({arguments(args)})")
        if n.spec.visual and n.props.get("字体"):
            emit("font = QtGui.QFont()")
            emit(f"font.fromString({n.props['字体']!r})")
            emit(f"{target}.setFont(font)")
        if n is doc.root:
            resize = "setFixedSize" if n.props["固定大小"] else "resize"
            emit(f"MainWindow.{resize}({n.rect[2]}, {n.rect[3]})")
            emit("self.centralwidget = QtWidgets.QWidget(MainWindow)")
            emit("self.centralwidget.setObjectName('centralwidget')")
            emit("MainWindow.setCentralWidget(self.centralwidget)")
            target = "self.centralwidget"
        for child in n.children:
            lines.append("")
            ref = "self." + child.name
            module = "QtWidgets" if child.spec.visual else "QtCore"
            emit(f"{ref} = {module}.{child.qt}({target})")
            if child.spec.visual and (not n.managed or n.qt == "QScrollArea"):
                emit(f"{ref}.setGeometry({arguments(child.rect)})")
            visit(child, ref)
            if n.qt in MANAGED:
                method, params = attachment(n, child)
                suffix = ", " + arguments(params) if params else ""
                emit(f"{target}.{method}({ref}{suffix})")
            if child.spec.visual and not child.props["可视"] and n.qt not in PAGED:
                emit(f"{ref}.hide()")
        if n.qt in PAGED:
            emit(f"{target}.setCurrentIndex({n.props['当前页']})")
        elif n.managed and n.qt not in MANAGED:
            kind = n.props["布局"]
            emit(f"layout = QtWidgets.{LAYOUT_CLASSES[kind]}({target})")
            emit(f"layout.setContentsMargins({arguments([n.props['边距']] * 4)})")
            emit(f"layout.setSpacing({n.props['间距']})")
            for child, position in layout_positions(n):
                if kind == "表单布局":
                    emit(f"layout.setWidget({arguments(position)}, self.{child.name})")
                else:
                    args = ", " + arguments(position) if position else ""
                    emit(f"layout.addWidget(self.{child.name}{args})")

    visit(doc.root, "MainWindow")
    return "\n".join(lines) + "\n"


def binding_lines(doc, stem, available_wrappers=None):
    chinese = doc.mode == "中文"
    imports = [f"import ui_{stem}"]
    if chinese:
        imports.append("from qtefun.组件.主窗口 import 主窗口")
    else:
        imports.append("from PySide6.QtWidgets import QMainWindow")
    body = [
        f"self.ui = ui_{stem}.Ui_MainWindow()",
        "self.ui.setupUi(self)",
        f"self.{doc.root.name} = self",
    ]
    if doc.version == 1:
        imports[:0] = [
            "import sys",
            "from PySide6.QtWidgets import *",
            "from PySide6.QtCore import *",
            "from PySide6.QtGui import *",
        ]
        imports.append("from qtefun.组件.容器 import 容器")
        body.extend(["self.centralwidget = 容器(self.ui.centralwidget)", "self.show()"])
    signals, timers = [], []
    for n in doc.root.walk():
        if n is doc.root:
            continue
        ref = "self.ui." + n.name
        name = n.spec.name if n.spec.legacy_wrapper else n.spec.optional_wrapper
        if (
            chinese
            and name
            and (n.spec.legacy_wrapper or available_wrappers is None or name in available_wrappers)
        ):
            imports.append(f"from qtefun.组件.{name} import {name}")
            body.append(f"self.{n.name} = {name}({ref})")
        else:
            body.append(f"self.{n.name} = {ref}")
        for key, fn in n.events.items():
            signal = n.spec.events[key]
            if signal in ("mousePressEvent", "mouseReleaseEvent"):
                signals.append(f"{ref}.{signal} = self.{fn}")
            else:
                signals.append(f"{ref}.{signal}.connect(self.{fn})")
        if n.qt == "QTimer" and n.props["自动启动"]:
            timers.append(f"{ref}.start()")
    body += signals + timers
    if fn := doc.root.events.get("创建完毕"):
        body.append(f"self.{fn}()")
    return list(dict.fromkeys(imports)), body


def _app(stem, legacy):
    if legacy:
        return """# ==导入模块==
# ==导入模块===
class MainWin(主窗口):
    def __init__(self):
        super().__init__()
        # ==绑定事件==
        # ==绑定事件===


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWin()
    sys.exit(app.exec())
"""
    return f'''import sys

from PySide6.QtWidgets import QApplication
from bind_{stem} import 窗口基类


class MainWin(窗口基类):
    """在这里编写业务代码。设计器只追加缺少的事件方法。"""


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWin()
    window.show()
    sys.exit(app.exec())
'''


def generate(
    doc: Document, stem: str, current: bytes | None = None, *, startup=None, available_wrappers=None
):
    doc.validate()
    identifier(stem, "文件名")
    imports, body = binding_lines(doc, stem, available_wrappers)
    legacy = doc.version == 1
    try:
        text = current.decode("utf-8-sig") if current is not None else _app(stem, legacy)
    except UnicodeError as exc:
        raise DesignError("业务代码必须使用 UTF-8 编码，原文件未修改。") from exc
    app = Application(text)
    app.check_bindings([n.name for n in doc.root.walk()], doc.handlers())
    files = {f"ui_{stem}.py": generated(ui_source(doc))}
    if legacy:
        app = app.update_legacy(imports, body, startup=startup or doc.root.events.get("创建完毕"))
    else:
        if not any(
            isinstance(s, ast.ImportFrom)
            and s.module == f"bind_{stem}"
            and any(alias.name == "窗口基类" for alias in s.names)
            for s in app.tree.body
        ):
            raise DesignError("入口文件未导入对应窗口基类，请检查入口或另存到空目录。")
        base = "主窗口" if doc.mode == "中文" else "QMainWindow"
        code = "\n".join(imports) + f"\n\n\nclass 窗口基类({base}):\n    def __init__(self):\n"
        code += "        super().__init__()\n" + textwrap.indent("\n".join(body), "        ") + "\n"
        files[f"bind_{stem}.py"] = generated(code)
    code = app.add_methods(doc.handlers())
    bom = b"\xef\xbb\xbf" if current and current.startswith(b"\xef\xbb\xbf") else b""
    files[f"app_{stem}.py"] = bom + code.encode()
    for filename, data in files.items():
        parsed(data.decode("utf-8-sig"), filename)
    return files

"""Narrow edits to business source. Never format, execute or regex-rewrite a module."""

import ast
import io
import tokenize
from dataclasses import dataclass

from designer.components import CATALOG
from designer.core.document import DesignError, identifier


def parsed(text, filename="app.py"):
    try:
        module = ast.parse(text, filename)
        compile(module, filename, "exec")
        return module
    except (SyntaxError, ValueError) as exc:
        raise DesignError(f"请先修复 {filename} 中的 Python 语法错误：{exc}") from exc


@dataclass
class Application:
    text: str

    def __post_init__(self):
        self.tree = parsed(self.text)
        classes = [n for n in self.tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWin"]
        if len(classes) != 1:
            raise DesignError("入口文件需要一个顶层 MainWin 类，已停止写入。")
        self.cls = classes[0]
        # Python counts physical CR/LF lines, not Unicode separators inside literals.
        self.lines = io.StringIO(self.text, newline="").readlines()
        self.newline = "\r\n" if "\r\n" in self.text else "\n"
        self.methods = {}
        for n in self.cls.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if n.name in self.methods and not n.decorator_list:
                    raise DesignError(f"MainWin 中有同名方法：{n.name}，请先解决冲突。")
                self.methods[n.name] = n

    def location(self, name):
        """One-based editor line and zero-based UTF-16 offset for JetBrains."""
        method = self.methods.get(name)
        if not method:
            raise DesignError(f"MainWin 中找不到事件函数「{name}」。")
        prefix = "".join(self.lines[: method.lineno - 1]).replace("\r\n", "\n")
        prefix += self.lines[method.lineno - 1][: method.col_offset]
        return method.lineno, len(prefix.encode("utf-16-le")) // 2

    def check_bindings(self, node_names, handlers):
        """Reject shadowing or non-callable event targets before producing a broken app."""
        attrs = set()
        for stmt in self.cls.body:
            if isinstance(stmt, ast.Assign):
                attrs.update(x.id for x in stmt.targets if isinstance(x, ast.Name))
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                attrs.add(stmt.target.id)
        collision = set(node_names) & (set(self.methods) | attrs)
        if collision:
            raise DesignError(f"组件名称与业务代码中的成员冲突：{', '.join(sorted(collision))}")
        for name in handlers:
            method = self.methods.get(name)
            if name in attrs or (
                method
                and any(isinstance(d, ast.Name) and d.id == "property" for d in method.decorator_list)
            ):
                raise DesignError(f"事件「{name}」指向属性，请选择方法。")
            if isinstance(method, ast.AsyncFunctionDef):
                raise DesignError(f"事件「{name}」是异步方法，请改用同步入口。")

    def add_methods(self, names):
        missing = [identifier(n) for n in dict.fromkeys(names) if n not in self.methods]
        if not missing:
            return self.text
        start = self.cls.body[0].lineno
        if start == self.cls.lineno:
            raise DesignError("请将 MainWin 类体单独放在下一行再添加事件。")
        line = self.lines[start - 1]
        indent = line[: len(line) - len(line.lstrip())]
        if not indent or not indent.isspace():
            raise DesignError("无法确定 MainWin 缩进，未写入。")
        block = []
        for name in missing:
            block.extend(["", f"{indent}def {name}(self, *args):", f"{indent}{indent}pass"])
        at = self.cls.end_lineno
        head = "".join(self.lines[:at])
        if not head.endswith("\n"):
            head += self.newline
        text = head + self.newline.join(block) + self.newline + "".join(self.lines[at:])
        result = Application(text)
        if not set(missing).issubset(result.methods):
            raise DesignError("新增事件函数校验失败，已停止写入。")
        return text

    def update_legacy(self, imports, bindings, *, keep_markers=True, startup=None):
        """Only replace the two original marked ranges, checked by token and scope."""
        init = self.methods.get("__init__")
        if not init:
            raise DesignError("找不到旧入口 MainWin.__init__。")
        marks = ["# ==导入模块==", "# ==导入模块===", "# ==绑定事件==", "# ==绑定事件==="]
        found = []
        for token in tokenize.generate_tokens(io.StringIO(self.text).readline):
            if token.type != tokenize.COMMENT:
                continue
            if token.string.strip() not in marks:
                if len(found) in (1, 3):
                    raise DesignError("生成区域含有手写注释，请先将注释移到标记外。")
                continue
            line, col = token.start
            if self.lines[line - 1][:col].strip():
                raise DesignError("生成区标记必须单独占一行。")
            found.append((token.string.strip(), line, col))
        if [item[0] for item in found] != marks:
            raise DesignError("旧入口的导入或事件绑定标记缺失、重复或顺序错误，请先恢复标记。")
        (_, a, acol), (_, b, bcol), (_, c, ccol), (_, d, dcol) = found
        if (
            acol
            or bcol
            or b >= self.cls.lineno
            or c <= init.lineno
            or ccol != dcol
            or ccol != init.body[0].col_offset
            or d
            > min([n.lineno for n in self.cls.body if n.lineno > init.lineno] + [len(self.lines) + 1])
        ):
            raise DesignError("生成区不在预期位置，请检查 MainWin 的标记。")
        # A moved marker must not swallow business functions or a different block.
        for stmt in self.tree.body:
            if a < stmt.lineno < b and (not _import_statement(stmt) or stmt.end_lineno >= b):
                raise DesignError("导入区域包含手写代码，已停止替换。")
        for stmt in init.body:
            if c < stmt.lineno < d and (
                stmt.end_lineno >= d or not _binding_statement(stmt, startup)
            ):
                raise DesignError("事件绑定区域包含其他逻辑，已停止替换。")
        nl = self.newline
        lines = self.lines.copy()
        pad = self.lines[c - 1][:ccol]
        if not keep_markers:
            for mark in (a, b, c, d):
                lines[mark - 1] = ""
        lines[c : d - 1] = [pad + s + nl for s in bindings]
        lines[a : b - 1] = [s + nl for s in imports]
        return Application("".join(lines))

    def retarget(self, old, new):
        """Update just a generated import in an explicitly requested Save As copy."""
        imports = [
            n for n in self.tree.body if isinstance(n, ast.ImportFrom) and n.module == f"bind_{old}"
        ]
        if len(imports) != 1:
            raise DesignError("无法确定原入口引用的绑定模块，请检查导入。")
        index = imports[0].lineno - 1
        lines = self.lines.copy()
        lines[index] = lines[index].replace(f"from bind_{old} import", f"from bind_{new} import", 1)
        return "".join(lines)

    def migrate(self, stem, startup=None):
        """Conservatively support the standard classic template, only in a new copy."""
        imports = [
            "import sys",
            "from PySide6.QtWidgets import *",
            "from PySide6.QtCore import *",
            "from PySide6.QtGui import *",
            f"from bind_{stem} import 窗口基类",
        ]
        # Keep the original wrapper names available to hand-written methods.
        for stmt in self.tree.body:
            if (
                isinstance(stmt, ast.ImportFrom)
                and (stmt.module or "").startswith("qtefun.组件.")
                and _import_statement(stmt)
            ):
                imports.append(ast.unparse(stmt))
        app = self.update_legacy(imports, ["self.show()"], keep_markers=False, startup=startup)
        lines = app.lines.copy()
        index = app.cls.lineno - 1
        if lines[index].strip() != "class MainWin(主窗口):":
            raise DesignError("旧入口使用了自定义基类，请手动迁移，以免丢失代码。")
        lines[index] = lines[index].replace("(主窗口)", "(窗口基类)")
        return "".join(lines)


WRAPPERS = {spec.name for spec in CATALOG.values() if spec.legacy_wrapper}
SIGNALS = {sig for spec in CATALOG.values() for sig in spec.events.values() if sig}
LEGACY_EVENTS = {"绑定事件" + name for spec in CATALOG.values() for name in spec.events}


def _import_statement(stmt):
    if not isinstance(stmt, (ast.Import, ast.ImportFrom)) or len(stmt.names) != 1:
        return False
    entry = stmt.names[0]
    if entry.asname:
        return False
    if isinstance(stmt, ast.Import):
        return entry.name == "sys" or entry.name.startswith("ui_")
    if stmt.level:
        return False
    if stmt.module in {"PySide6.QtWidgets", "PySide6.QtCore", "PySide6.QtGui"}:
        return entry.name in {"*", "QApplication", "QMainWindow"}
    return entry.name in WRAPPERS and stmt.module == "qtefun.组件." + entry.name


def _binding_statement(stmt, startup):
    """Allow only the shapes produced by the two classic generators."""
    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
        target = stmt.targets[0]
        if not isinstance(target, ast.Attribute):
            return False
        left = ast.unparse(target).split(".")
        value = stmt.value
        if target.attr in ("mousePressEvent", "mouseReleaseEvent"):
            return len(left) == 4 and left[:2] == ["self", "ui"] and _method(value)
        if len(left) != 2 or left[0] != "self":
            return False
        if isinstance(value, ast.Name):
            return value.id == "self"
        if isinstance(value, ast.Attribute):
            return ast.unparse(value) == "self.ui." + target.attr
        if isinstance(value, ast.Call) and not value.keywords:
            fn = ast.unparse(value.func)
            if target.attr == "ui":
                return not value.args and fn.startswith("ui_") and fn.endswith(".Ui_MainWindow")
            return (
                fn in WRAPPERS
                and len(value.args) == 1
                and ast.unparse(value.args[0]) == "self.ui." + target.attr
            )
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
        call = stmt.value
        name = ast.unparse(call.func)
        if call.keywords or not name.startswith("self."):
            return False
        if name == "self.ui.setupUi":
            return len(call.args) == 1 and ast.unparse(call.args[0]) == "self"
        parts = name.split(".")
        if not call.args and len(parts) == 2:
            return parts[1] in ("show", startup) or parts[1].endswith("创建完毕")
        if len(call.args) != 1 or not _method(call.args[0]):
            return False
        return (len(parts) == 3 and parts[2] in LEGACY_EVENTS) or (
            len(parts) == 5 and parts[1] == "ui" and parts[3] in SIGNALS and parts[4] == "connect"
        )
    return False


def _method(node):
    return (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "self"
    )

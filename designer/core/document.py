"""The widget tree is data. Qt objects, transient selections and file paths live elsewhere."""

import datetime
import keyword
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from PySide6.QtWidgets import QMainWindow

from designer.components import CATALOG, GEOMETRY, MANAGED, PAGE_HOSTS, PAGED


class DesignError(ValueError):
    """Validation or project conflict suitable for showing to the user."""


def uid():
    return uuid4().hex


def identifier(name: str, label="名称"):
    if (
        not isinstance(name, str)
        or not name.isidentifier()
        or keyword.iskeyword(name)
        or name.startswith("__")
        or unicodedata.normalize("NFKC", name) != name
    ):
        raise DesignError(
            f"{label}「{name}」无效，请使用中文、字母、数字或下划线，不能以数字开头或使用关键字。"
        )
    return name


@dataclass
class Node:
    qt: str
    name: str
    props: dict[str, Any]
    events: dict[str, str] = field(default_factory=dict)
    children: list["Node"] = field(default_factory=list)
    id: str = field(default_factory=uid)
    # Preserve extension keys owned by other versions.
    extra: dict = field(default_factory=dict)

    @classmethod
    def create(cls, qt, name, **props):
        if qt not in CATALOG:
            raise DesignError(f"暂不支持组件 {qt}，原文件未修改。")
        return cls(qt, name, {**CATALOG[qt].defaults(name), **props})

    @property
    def spec(self):
        return CATALOG[self.qt]

    @property
    def rect(self):
        return tuple(self.props.get(key, 0) for key in GEOMETRY)

    @rect.setter
    def rect(self, rect):
        for key, value in zip(GEOMETRY, rect, strict=True):
            if key in self.props:
                self.props[key] = value

    @property
    def managed(self):
        return self.qt in MANAGED or (
            self.spec.container and self.props.get("布局", "自由布局") != "自由布局"
        )

    def walk(self) -> Iterator["Node"]:
        yield self
        for child in self.children:
            yield from child.walk()

    def find(self, node_id):
        return next((n for n in self.walk() if n.id == node_id), None)

    def visual_children(self):
        return [child for child in self.children if child.spec.visual]


# Avoid overwriting Qt methods, the UI entry point and qtefun window properties.
RESERVED = {
    "ui",
    "setupUi",
    "centralwidget",
    "retranslateUi",
    "标题",
    "宽度",
    "高度",
    "左边",
    "顶边",
    "大小",
    "可视",
    "禁用",
    "位置",
    "名称",
    "self",
    "右边",
    "下边",
    "显示",
    "隐藏",
    "移动",
    "设置菜单栏",
    "设置背景颜色",
    "设置背景图片",
    "设置提示文本",
    "置鼠标样式",
    "取屏幕宽度",
    "取屏幕高度",
    "取屏幕分辨率",
    "消息框",
    "窗口居中",
    "打开文件选择器",
    "打开文件夹选择器",
    "打开文件保存选择器",
    "打开颜色选择器",
    "打开字体选择器",
    "打开输入框",
} | set(dir(QMainWindow))


def validate_node(node):
    if node.qt not in CATALOG:
        raise DesignError(f"无法识别组件类型 {node.qt}，请使用相应版本打开。")
    identifier(node.name)
    if not isinstance(node.id, str) or not node.id:
        raise DesignError(f"组件「{node.name}」缺少有效 ID。")
    if node.children and not node.spec.container:
        raise DesignError(f"「{node.name}」无法容纳子组件。")
    for key, spec in node.spec.properties.items():
        value = node.props.get(key)
        if spec.kind == "int":
            valid = type(value) is int and spec.minimum <= value <= spec.maximum
        elif spec.kind == "float":
            valid = type(value) in (int, float) and spec.minimum <= value <= spec.maximum
        elif spec.kind in ("date", "time"):
            try:
                pattern = "%Y-%m-%d" if spec.kind == "date" else "%H:%M:%S"
                parsed = datetime.datetime.strptime(value, pattern)
                valid = parsed.strftime(pattern) == value and (
                    spec.kind == "time" or parsed.year >= 1752
                )
            except (ValueError, TypeError):
                valid = False
        elif spec.kind == "bool":
            valid = type(value) is bool
        elif spec.kind == "choice":
            valid = value in spec.options
        else:
            valid = isinstance(value, str)
        if not valid:
            raise DesignError(f"「{node.name}」的「{key}」属性无效：{value!r}")
    p = node.props
    if node.qt in PAGE_HOSTS and any(c.qt != "QWidget" for c in node.children):
        raise DesignError(f"「{node.name}」只能直接包含内容页，请将组件放入页面。")
    if node.qt in PAGED and p["当前页"] >= max(1, len(node.children)):
        raise DesignError("当前页超出可用页面范围，第一页的编号为 0。")
    if node.qt == "QScrollArea" and len(node.children) > 1:
        raise DesignError("滚动容器只能有一个内容页。")
    if node.qt == "QComboBox" and p["列表项"] and p["当前索引"] >= len(p["列表项"].splitlines()):
        raise DesignError("当前索引超出组合框列表，请从 0 开始设置。")
    if node.spec.visual:
        for dimension in ("宽度", "高度"):
            if p["最小" + dimension] > p["最大" + dimension]:
                raise DesignError(f"「{node.name}」的最小{dimension}不能大于最大{dimension}。")
    if "数值" in node.spec.fields and not p["最小值"] <= p["数值"] <= p["最大值"]:
        raise DesignError(f"「{node.name}」数值需介于最小值和最大值之间。")
    if node.qt == "QTableWidget":
        columns = len(p["表头"].splitlines())
        rows = p["单元格"].splitlines()
        if not columns or columns * p["行数"] > 200000:
            raise DesignError("表格需要至少一列表头，最多支持 20 万个单元格。")
        if len(rows) > p["行数"] or any(len(r.split("\t")) > columns for r in rows):
            raise DesignError("单元格内容超出表格大小，请先增加行数或表头。")
    for key, handler in node.events.items():
        if key not in node.spec.events:
            raise DesignError(f"「{node.name}」有未知事件「{key}」，请检查设计文件。")
        identifier(handler, "事件函数名")


@dataclass
class Document:
    root: Node
    version: int = 2
    mode: str = "中文"
    extra: dict = field(default_factory=dict)

    @classmethod
    def new(cls, name="启动窗口", mode="中文"):
        return cls(Node.create("QMainWindow", name), mode=mode)

    def nodes(self):
        return {n.id: n for n in self.root.walk()}

    def parents(self):
        return {child.id: parent for parent in self.root.walk() for child in parent.children}

    def handlers(self):
        return list(dict.fromkeys(fn for n in self.root.walk() for fn in n.events.values()))

    def available(self, stem):
        names = {n.name for n in self.root.walk()} | set(self.handlers())
        number = 1
        while f"{stem}{number}" in names:
            number += 1
        return f"{stem}{number}"

    def validate(self):
        if (
            self.root.qt != "QMainWindow"
            or self.version not in (1, 2)
            or self.mode not in ("中文", "原生")
        ):
            raise DesignError("不支持的窗口、设计文件版本或生成模式。")
        names, ids = set(), set()
        for node in self.root.walk():
            validate_node(node)
            if node.name in names or node.id in ids:
                raise DesignError(f"重复的组件名称或 ID：{node.name}")
            if node is not self.root and any(not c.spec.visual for c in node.children):
                raise DesignError("非可视组件只能放在主窗口下。")
            if node is not self.root and node.qt == "QMainWindow":
                raise DesignError("不能嵌套主窗口。")
            if node.name in RESERVED:
                raise DesignError(f"组件名称「{node.name}」与内置属性冲突。")
            names.add(node.name)
            ids.add(node.id)
            if self.version == 1 and (
                node.managed
                or not node.spec.legacy_wrapper
                or (node is not self.root and node.children)
            ):
                raise DesignError("旧格式无法可靠保存此组件或布局，请先使用「另存为新版工程」。")
        for handler in self.handlers():
            if handler in names or handler in RESERVED:
                raise DesignError(f"事件函数名「{handler}」与组件或内置属性冲突。")

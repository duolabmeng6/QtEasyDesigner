"""Versioned JSON. Read classic centralwidget files without flattening their contents."""

import json
from copy import deepcopy

from designer.core.document import DesignError, Document, Node


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise DesignError(f"设计文件有重复的字段「{key}」。")
        result[key] = value
    return result


def _mapping(value):
    if not isinstance(value, dict):
        raise DesignError("设计文件中缺少有效的对象或属性表。")
    return value


def _children(data):
    children = data.get("子组件", [])
    if not isinstance(children, list):
        raise DesignError("「子组件」必须是数组。")
    return children


def _read_v2(raw):
    data = dict(_mapping(raw))
    node = Node.create(data.pop("类型"), data.pop("名称"))
    node.id = data.pop("id")
    node.props.update(_mapping(data.pop("属性")))
    node.events = _mapping(data.pop("事件", {}))
    node.children = [_read_v2(child) for child in _children(data)]
    data.pop("子组件", None)
    node.extra = data
    return node


def _read_legacy(raw):
    data = dict(_mapping(raw))
    node = Node.create(data.pop("组件类型"), data.pop("组件名称"))
    attrs = dict(_mapping(data.pop("组件属性")))
    if attrs.pop("名称", node.name) != node.name or attrs.pop("组件类型", node.qt) != node.qt:
        raise DesignError(f"旧文件组件名称或类型不一致：{node.name}")
    if "禁止" in attrs and "禁用" not in attrs:
        attrs["禁用"] = attrs.pop("禁止")
    if "事件窗口创建完毕" in attrs and "事件创建完毕" not in attrs:
        attrs["事件创建完毕"] = attrs.pop("事件窗口创建完毕")
    flags = {key for key, spec in node.spec.properties.items() if spec.kind == "bool"} | {
        "可视",
        "禁用",
    }
    for key, value in attrs.items():
        if key.startswith("事件"):
            if value not in (None, "None", ""):
                node.events[key[2:]] = value
        elif key in flags:
            if value in (True, 1, "真", "True", "true", "1"):
                node.props[key] = True
            elif value in (False, 0, "假", "False", "false", "0"):
                node.props[key] = False
            else:
                raise DesignError(f"「{node.name}」中 {key} 不是逻辑值。")
        else:
            node.props[key] = value
    children = _children(data)
    if node.qt == "QMainWindow":
        if (
            len(children) != 1
            or _mapping(children[0]).get("组件名称") != "centralwidget"
            or children[0].get("组件类型") != "QWidget"
        ):
            raise DesignError("旧工程缺少唯一的 centralwidget 容器。")
        node.extra["central"] = {k: v for k, v in children[0].items() if k != "子组件"}
        children = _children(children[0])
        if not node.events.get("创建完毕") and not data.pop("禁用创建事件", False):
            node.events["创建完毕"] = f"{node.name}创建完毕"
    node.children = [_read_legacy(child) for child in children]
    node.extra["raw"] = {k: v for k, v in data.items() if k != "子组件"}
    node.extra["attrs"] = attrs
    return node


def loads(source: str | bytes) -> Document:
    try:
        data = _mapping(json.loads(source, object_pairs_hook=_unique))
        if "格式版本" in data:
            if data.pop("格式版本") != 2:
                raise DesignError("该设计文件版本暂不支持。")
            root = _read_v2(data.pop("根组件"))
            if data.pop("窗口名称", root.name) != root.name:
                raise DesignError("窗口名称与根组件名称不一致。")
            doc = Document(root, mode=data.pop("生成模式", "中文"), extra=data)
        else:
            doc = Document(_read_legacy(data), version=1)
        doc.validate()
        return doc
    except DesignError:
        raise
    except json.JSONDecodeError as exc:
        raise DesignError(f"JSON 解析失败，第 {exc.lineno} 行，第 {exc.colno} 列：{exc.msg}") from exc
    except (KeyError, TypeError, ValueError, RecursionError) as exc:
        raise DesignError(f"设计文件结构错误：{exc}") from exc


def _write_v2(node):
    return {
        **node.extra,
        "id": node.id,
        "类型": node.qt,
        "名称": node.name,
        "属性": node.props,
        "事件": node.events,
        "子组件": [_write_v2(c) for c in node.children],
    }


def _write_legacy(node, parent, parent_type):
    attrs = dict(node.extra.get("attrs", {}))
    defaults = node.spec.defaults(node.name)
    for key, val in node.props.items():
        if (
            key in attrs
            or key in ("左边", "顶边", "宽度", "高度", "标题", "内容", "禁用", "可视")
            or val != defaults.get(key)
        ):
            attrs[key] = int(val) if isinstance(val, bool) else val
    for key in list(attrs):
        if (
            key.startswith("事件")
            and key[2:] not in node.events
            and attrs[key] not in (None, "None", "")
        ):
            attrs[key] = ""
    attrs.update({"事件" + k: v for k, v in node.events.items()})
    if node.qt == "QMainWindow":
        central = dict(node.extra.get("central", {}))
        central.update(
            组件类型="QWidget",
            组件名称="centralwidget",
            父组件=node.name,
            父组件类型=node.qt,
            子组件=[_write_legacy(c, "centralwidget", "QWidget") for c in node.children],
        )
        central.setdefault("组件属性", {})
        children = [central]
    else:
        children = [_write_legacy(c, node.name, node.qt) for c in node.children]
    raw = dict(node.extra.get("raw", {}))
    if node.qt == "QMainWindow" and "创建完毕" not in node.events:
        raw["禁用创建事件"] = True
    return {
        **raw,
        "组件名称": node.name,
        "组件类型": node.qt,
        "组件属性": {"组件类型": node.qt, "名称": node.name, **attrs},
        "父组件": parent,
        "父组件类型": parent_type,
        "子组件": children,
    }


def dumps(doc: Document) -> bytes:
    doc.validate()
    if doc.version == 1:
        data = _write_legacy(doc.root, "根组件", "根组件")
    else:
        data = {
            **doc.extra,
            "格式版本": 2,
            "窗口名称": doc.root.name,
            "生成模式": doc.mode,
            "根组件": _write_v2(doc.root),
        }
    return (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def upgraded(doc: Document) -> Document:
    result = deepcopy(doc)
    if result.version == 1:
        result.version = 2
        for node in result.root.walk():
            node.extra = {}
    return result

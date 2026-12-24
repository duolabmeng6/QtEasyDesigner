"""Each tab owns one history and a separate, non-persistent view state."""

from copy import deepcopy
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QUndoCommand, QUndoStack

from designer.components import CATALOG, MANAGED, PAGE_HOSTS, PAGED
from designer.core.document import DesignError, Document, Node, uid


@dataclass
class ViewState:
    selected: list[str] = field(default_factory=list)
    hidden: set[str] = field(default_factory=set)
    locked: set[str] = field(default_factory=set)
    pages: dict[str, str] = field(default_factory=dict)


class Edit(QUndoCommand):
    """Store value objects only. Adjacent commands share the immutable prior state."""

    def __init__(self, session, label, after, selection):
        super().__init__(label)
        self.session = session
        self.before = (session.doc, session.view.selected)
        self.after = (after, selection)

    def undo(self):
        self.session.apply(*self.before)

    def redo(self):
        self.session.apply(*self.after)


class Session(QObject):
    changed = Signal()
    selection_changed = Signal()
    view_changed = Signal()

    def __init__(self, doc: Document, parent=None):
        super().__init__(parent)
        doc.validate()
        self.history = QUndoStack(self)
        self.history.setUndoLimit(150)
        self.view = ViewState()
        self.apply(doc, [doc.root.id])

    def apply(self, doc, selection):
        self.doc = doc
        self.nodes = doc.nodes()
        self.parents = doc.parents()
        self.view.selected = selection
        for node in self.nodes.values():
            if node.qt in PAGED and node.id in self.view.pages:
                chosen = self.view.pages[node.id]
                if chosen not in {c.id for c in node.children} or node.id in selection:
                    self.view.pages.pop(node.id)
        self._reveal_selection()
        self.changed.emit()
        self.selection_changed.emit()

    def select(self, ids):
        selection = list(dict.fromkeys(i for i in ids if i in self.nodes and i != self.doc.root.id))
        selection = selection or [self.doc.root.id]
        if selection != self.view.selected:
            self.view.selected = selection
            if self._reveal_selection():
                self.view_changed.emit()
            self.selection_changed.emit()

    def _reveal_selection(self):
        node = self.selected[0]
        changed = False
        while node.id in self.parents:
            parent = self.parents[node.id]
            if parent.qt in PAGED and self.content(parent) is not node:
                self.view.pages[parent.id] = node.id
                changed = True
            node = parent
        return changed

    def content(self, host):
        if host.qt not in PAGE_HOSTS or not host.children:
            return host
        chosen = self.view.pages.get(host.id)
        return next(
            (child for child in host.children if child.id == chosen),
            host.children[host.props.get("当前页", 0)],
        )

    def inactive(self, i):
        while i in self.parents:
            parent = self.parents[i]
            if parent.qt in PAGED and self.content(parent).id != i:
                return True
            i = parent.id
        return False

    @staticmethod
    def _append_page(doc, host):
        page = Node.create("QWidget", doc.available("页面"), 页标题=f"第 {len(host.children) + 1} 页")
        host.children.append(page)
        return page

    def add_page(self):
        host = self.selected[0]
        while host.id in self.parents and host.qt not in PAGED:
            host = self.parents[host.id]
        if host.qt not in PAGED:
            raise DesignError("请选择选项卡或堆叠窗口。")
        self._editable([host.id])
        doc = deepcopy(self.doc)
        page = self._append_page(doc, doc.root.find(host.id))
        self._commit("新增页面", doc, [page.id])

    @property
    def selected(self):
        return [self.nodes[i] for i in self.view.selected]

    def has_flag(self, key, node_id):
        while node_id:
            if node_id in getattr(self.view, key):
                return True
            parent = self.parents.get(node_id)
            node_id = parent.id if parent else None
        return False

    def toggle(self, key, node_id):
        if node_id != self.doc.root.id and (key != "hidden" or self.nodes[node_id].spec.visual):
            getattr(self.view, key).symmetric_difference_update({node_id})
            self.view_changed.emit()

    def movable(self, node_id):
        return (
            node_id in self.parents
            and self.nodes[node_id].spec.visual
            and not self.parents[node_id].managed
            and not self.has_flag("locked", node_id)
        )

    def _commit(self, label, after, selection=None):
        if after == self.doc:
            return
        after.validate()
        self.history.push(Edit(self, label, after, selection or self.view.selected))

    def _editable(self, ids):
        if any(self.has_flag("locked", i) for i in ids):
            raise DesignError("选中的组件已锁定，请在组件树中解锁。")

    def set_property(self, key, value=None, ids=None, *, reset=False):
        ids = ids or self.view.selected
        self._editable(ids)
        doc = deepcopy(self.doc)
        nodes = doc.nodes()
        for i in ids:
            n = nodes[i]
            if reset:
                value = n.spec.defaults(n.name)[key]
            if key == "布局":
                self._editable(child.id for child in n.visual_children())
            if key == "名称":
                n.name = value
            elif key in n.props:
                if (
                    key in ("左边", "顶边", "宽度", "高度")
                    and i in self.parents
                    and self.parents[i].managed
                ):
                    raise DesignError("组件由布局管理，请先解除布局。")
                n.props[key] = value
                if n.qt == "QPushButton" and key == "选中" and value:
                    n.props["可选"] = True
                if n.qt == "QPushButton" and key == "可选" and not value:
                    n.props["选中"] = False
            else:
                raise DesignError(f"组件「{n.name}」没有属性「{key}」。")
        self._commit(f"修改{key}", doc)

    def bind(self, node_id, event, handler):
        self._editable([node_id])
        doc = deepcopy(self.doc)
        n = doc.root.find(node_id)
        if handler:
            n.events[event] = handler
        else:
            n.events.pop(event, None)
        self._commit(f"绑定{event}" if handler else f"解除{event}", doc)

    def geometry(self, rects, label="移动组件"):
        doc = deepcopy(self.doc)
        nodes = doc.nodes()
        for i, rect in rects.items():
            if i == doc.root.id or self.movable(i):
                nodes[i].rect = rect
        self._commit(label, doc)

    def move(self, dx, dy):
        rects = {}
        for n in self.top_selection():
            if self.movable(n.id):
                x, y, w, h = n.rect
                rects[n.id] = (x + dx, y + dy, w, h)
        self.geometry(rects)

    def insert(self, qt, pos=(24, 24), size=None, parent=None):
        doc = deepcopy(self.doc)
        target = doc.root.find(parent) if parent and CATALOG[qt].visual else doc.root
        if not target or not target.spec.container:
            raise DesignError("请将组件放入窗口或容器。")
        self._editable([target.id])
        target = self.content(target)
        self._editable([target.id])
        node = Node.create(qt, doc.available(CATALOG[qt].name))
        if node.spec.visual:
            node.rect = (*pos, *(size or node.spec.size))
        target.children.append(node)
        if qt in PAGE_HOSTS:
            self._append_page(doc, node)
            if qt in PAGED:
                self._append_page(doc, node)
        self._commit("创建" + node.spec.name, doc, [node.id])
        return node.id

    def top_selection(self):
        """When both parent and child are selected only edit the subtree once."""
        selected = set(self.view.selected)
        result = []
        for n in self.selected:
            ancestor = self.parents.get(n.id)
            while ancestor and ancestor.id not in selected:
                ancestor = self.parents.get(ancestor.id)
            if not ancestor and n is not self.doc.root:
                result.append(n)
        return result

    def delete(self):
        ids = {n.id for n in self.top_selection()}
        if not ids:
            return
        self._editable(c.id for i in ids for c in self.nodes[i].walk())
        doc = deepcopy(self.doc)
        for n in doc.root.walk():
            n.children = [c for c in n.children if c.id not in ids]
            if n.qt in PAGE_HOSTS and not n.children:
                raise DesignError("容器至少需要一个内容页。")
            if n.qt in PAGED:
                n.props["当前页"] = min(n.props["当前页"], len(n.children) - 1)
        self._commit("删除组件", doc, [doc.root.id])

    def paste(self, copies, parent=None):
        if not copies:
            return
        doc = deepcopy(self.doc)
        target = doc.root.find(parent) if parent else doc.root
        if not target or not target.spec.container:
            raise DesignError("请先选择容器。")
        self._editable([target.id])
        target = self.content(target)
        self._editable([target.id])
        selection = []
        for n in deepcopy(copies):
            for c in n.walk():
                c.id = uid()
                c.name = doc.available(c.spec.name)
                # Include names already allocated in this pasted subtree.
                if c is n:
                    (target if n.spec.visual else doc.root).children.append(n)
            if n.spec.visual:
                x, y, w, h = n.rect
                n.rect = x + 16, y + 16, w, h
            selection.append(n.id)
        self._commit("粘贴组件", doc, selection)

    def reparent(self, node_id, target_id, index=None, pos=None):
        doc = deepcopy(self.doc)
        nodes, parents = doc.nodes(), doc.parents()
        node, target = nodes[node_id], nodes[target_id]
        if node is doc.root or node.find(target_id) or not target.spec.container:
            raise DesignError("无法移动至该位置，请选择其他容器。")
        if not node.spec.visual and target is not doc.root:
            raise DesignError("非可视组件只能放在主窗口下。")
        if parents[node_id].qt in PAGE_HOSTS and parents[node_id] is not target:
            raise DesignError("页面只能在所属容器内排序。")
        if target.qt in PAGE_HOSTS and parents[node_id] is not target:
            target = self.content(target)
        self._editable([node_id, target.id])
        parents[node_id].children.remove(node)
        target.children.insert(len(target.children) if index is None else index, node)
        if pos and node.spec.visual:
            node.rect = (*pos, *node.rect[2:])
        self._commit("调整组件层级", doc, [node_id])

    def layout(self, kind):
        """Apply to a container or wrap only selected siblings in one undo step."""
        selected = self.selected
        if len(selected) == 1 and selected[0].spec.container:
            parent = selected[0]
        else:
            parent = self.parents.get(selected[0].id)
            if not parent or not all(
                self.parents.get(n.id) is parent and n.spec.visual for n in selected
            ):
                raise DesignError("请先选择容器或同一容器内的可视组件。")
        if len(selected) > 1 and parent.qt in PAGE_HOSTS:
            raise DesignError("请先选择一个页面，再为页面中的组件设置布局。")
        parent = self.content(parent)
        if parent.qt in MANAGED:
            raise DesignError("此容器已自动管理布局。")
        ids = {n.id for n in selected}
        self._editable([parent.id, *ids])
        doc = deepcopy(self.doc)
        target = doc.root.find(parent.id)
        partial = len(selected) > 1 and len(selected) < len(parent.visual_children())
        if partial and kind != "自由布局":
            if parent.managed:
                raise DesignError("请先解除父布局，再为部分组件创建独立布局。")
            children = [n for n in target.children if n.id in ids]
            first = target.children.index(children[0])
            target.children = [n for n in target.children if n.id not in ids]
            left = min(n.rect[0] for n in children)
            top = min(n.rect[1] for n in children)
            right = max(n.rect[0] + n.rect[2] for n in children)
            bottom = max(n.rect[1] + n.rect[3] for n in children)
            group = Node.create("QWidget", doc.available("布局容器"), 边距=0)
            group.rect = (left, top, right - left, bottom - top)
            for node in children:
                x, y, w, h = node.rect
                node.rect = x - left, y - top, w, h
            group.children = children
            target.children.insert(first, group)
            target = group
        else:
            self._editable(n.id for n in target.visual_children())
        target.props["布局"] = kind
        self._commit("解除布局" if kind == "自由布局" else kind, doc, [target.id])

    def align(self, action):
        nodes = self.selected
        if (
            len(nodes) < 2
            or any(not self.movable(n.id) for n in nodes)
            or len({self.parents[n.id].id for n in nodes}) != 1
        ):
            raise DesignError("请在同一自由布局中选择至少两个未锁定的组件。")
        rects = {}
        if action in ("水平分布", "垂直分布"):
            if len(nodes) < 3:
                raise DesignError("等距分布需要至少三个组件。")
            axis = int(action == "垂直分布")
            nodes.sort(key=lambda n: n.rect[axis])
            start = nodes[0].rect[axis]
            distance = nodes[-1].rect[axis] - start
            gap = (distance - sum(n.rect[axis + 2] for n in nodes[:-1])) / (len(nodes) - 1)
            for n in nodes:
                rect = list(n.rect)
                rect[axis] = round(start)
                rects[n.id] = rect
                start += rect[axis + 2] + gap
        else:
            a, b, c, d = nodes[0].rect
            for n in nodes:
                x, y, w, h = n.rect
                match action:
                    case "左对齐":
                        x = a
                    case "右对齐":
                        x = a + c - w
                    case "顶对齐":
                        y = b
                    case "底对齐":
                        y = b + d - h
                    case "水平居中":
                        x = a + (c - w) // 2
                    case "垂直居中":
                        y = b + (d - h) // 2
                    case "等宽":
                        w = c
                    case "等高":
                        h = d
                    case "等尺寸":
                        w, h = c, d
                    case _:
                        raise DesignError("未知对齐命令。")
                rects[n.id] = (x, y, w, h)
        self.geometry(rects, action)

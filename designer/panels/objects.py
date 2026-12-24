from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTreeWidget, QTreeWidgetItem

from designer.core.document import DesignError
from designer.ui.icons import icon
from designer.ui.theme import LIGHT

ROLE = Qt.ItemDataRole.UserRole


class ObjectTree(QTreeWidget):
    message = Signal(str)
    reveal = Signal(str)
    context = Signal()
    rename = Signal(str)

    def __init__(self):
        super().__init__()
        self.session = None
        self.theme = LIGHT
        self.rows = {}
        self.query = ""
        self.setColumnCount(3)
        self.setHeaderHidden(True)
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.header().setMinimumSectionSize(19)
        for i in (1, 2):
            self.header().setSectionResizeMode(i, QHeaderView.ResizeMode.Fixed)
            self.setColumnWidth(i, 28)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda: self.context.emit())
        self.setIconSize(QSize(16, 16))
        self.setIndentation(17)
        self.setExpandsOnDoubleClick(False)
        self.itemSelectionChanged.connect(self.select_nodes)
        self.itemClicked.connect(self.on_clicked)
        self.itemDoubleClicked.connect(
            lambda item, col: self.rename.emit(item.data(0, ROLE)) if col == 0 else None
        )

    def on_clicked(self, item, col):
        i = item.data(0, ROLE)
        if col:
            self.session.toggle("hidden" if col == 1 else "locked", i)
        else:
            self.reveal.emit(i)

    def select_nodes(self):
        if self.session and self.selectedItems():
            self.session.select([item.data(0, ROLE) for item in self.selectedItems()])

    def sync_selection(self):
        with QSignalBlocker(self):
            self.clearSelection()
            if self.session:
                for i in self.session.view.selected:
                    if i in self.rows:
                        self.rows[i].setSelected(True)
                if self.session.view.selected[0] in self.rows:
                    self.scrollToItem(self.rows[self.session.view.selected[0]])

    def refresh(self, session):
        with QSignalBlocker(self):
            closed = {i for i, r in self.rows.items() if r.childCount() and not r.isExpanded()}
            self.clear()
            self.rows = {}
            self.session = session
            if not session:
                return
            t = self.theme
            for n in session.nodes.values():
                parent = session.parents.get(n.id)
                row = QTreeWidgetItem(self.rows[parent.id] if parent else self, [n.name])
                self.rows[n.id] = row
                row.setSizeHint(0, QSize(0, 27))
                row.setData(0, ROLE, n.id)
                row.setToolTip(0, n.name + " · " + n.qt)
                row.setIcon(0, icon(n.spec.icon, t.accent if n.spec.container else t.muted))
                if parent:
                    hidden, locked = n.id in session.view.hidden, n.id in session.view.locked
                    if n.spec.visual:
                        row.setIcon(
                            1, icon("hidden" if hidden else "eye", t.accent if hidden else t.subtle)
                        )
                        row.setToolTip(1, "仅在画布中显示 / 隐藏，不影响运行")
                    row.setIcon(
                        2, icon("lock" if locked else "unlock", t.accent if locked else t.subtle)
                    )
                    row.setToolTip(2, "锁定 / 解锁")
                    if session.has_flag("hidden", n.id):
                        row.setForeground(0, QColor(t.subtle))
                row.setExpanded(n.id not in closed)
            self.filter(self.query)
            self.sync_selection()

    def filter(self, text):
        self.query = text
        if not self.session:
            return
        query = text.strip().casefold()
        visible = set()
        for i, node in reversed(self.session.nodes.items()):
            if i in visible or query in f"{node.name} {node.spec.name} {node.qt}".casefold():
                visible.add(i)
                if parent := self.session.parents.get(i):
                    visible.add(parent.id)
        for i, item in self.rows.items():
            item.setHidden(i not in visible)
            if query and i in visible:
                item.setExpanded(True)

    def dropEvent(self, event):
        items = self.selectedItems()
        item = self.itemAt(event.position().toPoint())
        if not item or len(items) != 1 or event.source() != self:
            event.ignore()
            return
        s = self.session
        i = items[0].data(0, ROLE)
        target = item.data(0, ROLE)
        if target == i:
            event.ignore()
            return
        where = self.dropIndicatorPosition()
        flag = QAbstractItemView.DropIndicatorPosition
        index = None
        if where in (flag.AboveItem, flag.BelowItem) and target in s.parents:
            parent = s.parents[target]
            index = parent.children.index(s.nodes[target]) + int(where == flag.BelowItem)
            if s.parents.get(i) is parent and parent.children.index(s.nodes[i]) < index:
                index -= 1
            target = parent.id
        try:
            pos = None if s.parents.get(i) is s.nodes[target] else (12, 26)
            s.reparent(i, target, index, pos)
        except DesignError as exc:
            self.message.emit(str(exc))
        # The session has already rebuilt the tree. Don't let QAbstractItemView
        # perform its own removal after returning from a drag.
        event.ignore()

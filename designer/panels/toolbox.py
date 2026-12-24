from functools import lru_cache

from PySide6.QtCore import QMimeData, QSize, Qt, Signal
from PySide6.QtGui import QColor, QDrag
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from designer.canvas.surface import MIME
from designer.components import CATALOG
from designer.ui.icons import icon
from designer.ui.theme import LIGHT
from designer.ui.widgets import label, search

ROLE = Qt.ItemDataRole.UserRole


# Explicit search aliases keep the toolbox lightweight and disambiguate polyphones.
ALIASES = {
    "日期编辑框": "ri qi bian ji kuang",
    "时间编辑框": "shi jian bian ji kuang",
    "小数编辑框": "xiao shu bian ji kuang",
    "快捷键编辑框": "kuai jie jian bian ji kuang",
    "文本浏览框": "wen ben liu lan kuang",
    "数码显示框": "shu ma xian shi kuang",
    "分割线": "fen ge xian",
    "选项卡": "xuan xiang ka",
    "堆叠窗口": "dui die chuang kou",
    "分割器": "fen ge qi",
    "滚动容器": "gun dong rong qi",
    "按钮": "an niu",
    "标签": "biao qian",
    "单行编辑框": "dan hang bian ji kuang",
    "复选框": "fu xuan kuang",
    "单选框": "dan xuan kuang",
    "组合框": "zu he kuang",
    "纯文本编辑框": "chun wen ben bian ji kuang",
    "富文本编辑框": "fu wen ben bian ji kuang",
    "分组框": "fen zu kuang",
    "容器": "rong qi",
    "整数编辑框": "zheng shu bian ji kuang",
    "滑块条": "hua kuai tiao",
    "进度条": "jin du tiao",
    "列表框": "lie biao kuang",
    "树形框": "shu xing kuang",
    "表格": "biao ge",
    "时钟": "shi zhong",
}


@lru_cache
def keywords(qt):
    spec = CATALOG[qt]
    syllables = ALIASES.get(spec.name, "").split()
    return " ".join(
        (spec.name, spec.qt, "".join(syllables), "".join(s[0] for s in syllables))
    ).casefold()


class Tools(QTreeWidget):
    def startDrag(self, actions):
        item = self.currentItem()
        qt = item and item.data(0, ROLE)
        if not qt:
            return
        drag = QDrag(self)
        data = QMimeData()
        data.setData(MIME, qt.encode())
        drag.setMimeData(data)
        drag.setPixmap(item.icon(0).pixmap(28, 28))
        drag.exec(Qt.DropAction.CopyAction)


class Toolbox(QWidget):
    chosen = Signal(str)
    insert = Signal(str)

    def __init__(self, settings):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setObjectName("panel")
        self.settings = settings
        self.theme = LIGHT
        self.favorites = set(settings.value("favorites", [], list))
        self.recent = settings.value("recent", [], list)
        self.collapsed = {"最近使用", "输入与显示", "数据组件", "非可视组件"}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 10, 9, 6)
        layout.setSpacing(7)
        self.filter = search("搜索组件 / 拼音 / Qt")
        layout.addWidget(self.filter)
        self.tree = Tools()
        self.tree.setObjectName("tools")
        self.tree.setColumnCount(2)
        self.tree.setHeaderHidden(True)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.tree.header().setMinimumSectionSize(22)
        self.tree.setColumnWidth(1, 27)
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(11)
        self.tree.setIconSize(QSize(17, 17))
        self.tree.setDragEnabled(True)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.tree.itemClicked.connect(self.clicked)
        self.tree.itemDoubleClicked.connect(self.double_clicked)
        self.tree.itemExpanded.connect(lambda item: self.expansion(item, True))
        self.tree.itemCollapsed.connect(lambda item: self.expansion(item, False))
        self.filter.textChanged.connect(self.refresh)
        self.filter.returnPressed.connect(self.first)
        layout.addWidget(self.tree)
        self.note = label("拖入画布  ·  双击添加", "secondary")
        self.note.setContentsMargins(4, 3, 0, 3)
        layout.addWidget(self.note)
        self.refresh()

    def expansion(self, item, expanded):
        item.setIcon(0, icon("down" if expanded else "right", self.theme.muted))
        if not self.filter.text():
            if expanded:
                self.collapsed.discard(item.text(0))
            else:
                self.collapsed.add(item.text(0))

    def refresh(self):
        t = self.theme
        pos = self.tree.verticalScrollBar().value()
        self.tree.clear()
        query = self.filter.text().strip().casefold()
        groups = {}
        if not query:
            groups["我的收藏"] = [k for k in CATALOG if k in self.favorites]
            groups["最近使用"] = [k for k in self.recent if k in CATALOG]
        for qt, spec in CATALOG.items():
            if qt != "QMainWindow" and query in keywords(qt):
                groups.setdefault("搜索结果" if query else spec.group, []).append(qt)
        for name, items in groups.items():
            if not items:
                continue
            section = QTreeWidgetItem(self.tree, [name])
            section.setFlags(Qt.ItemFlag.ItemIsEnabled)
            section.setFirstColumnSpanned(True)
            section.setSizeHint(0, QSize(0, 31))
            font = section.font(0)
            font.setPixelSize(12)
            font.setBold(True)
            section.setFont(0, font)
            section.setForeground(0, QColor(t.muted))
            section.setIcon(0, icon("right", t.muted))
            for qt in items:
                spec = CATALOG[qt]
                item = QTreeWidgetItem(section, [spec.name])
                item.setData(0, ROLE, qt)
                item.setSizeHint(0, QSize(0, 31))
                item.setIcon(0, icon(spec.icon, t.accent))
                item.setIcon(
                    1,
                    icon("star", "#eca32c" if qt in self.favorites else t.dots, qt in self.favorites),
                )
                item.setToolTip(1, "取消收藏" if qt in self.favorites else "加入收藏")
                item.setToolTip(0, f"{spec.name} · {qt}\n{spec.hint or '双击添加或拖到画布中'}")
            section.setExpanded(bool(query) or name not in self.collapsed)
        if not self.tree.topLevelItemCount():
            empty = QTreeWidgetItem(self.tree, ["未找到匹配组件"])
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
        self.tree.verticalScrollBar().setValue(pos)

    def clicked(self, item, col):
        qt = item.data(0, ROLE)
        if not qt:
            item.setExpanded(not item.isExpanded())
        elif col == 1:
            self.favorites.symmetric_difference_update({qt})
            self.settings.setValue("favorites", sorted(self.favorites))
            self.refresh()
        else:
            self.chosen.emit(qt)

    def double_clicked(self, item, col):
        qt = item.data(0, ROLE)
        if qt and col == 0:
            self.insert.emit(qt)

    def first(self):
        group = self.tree.topLevelItem(0)
        if group and group.childCount():
            self.insert.emit(group.child(0).data(0, ROLE))

    def record(self, qt):
        self.recent = [qt] + [name for name in self.recent if name != qt][:4]
        self.settings.setValue("recent", self.recent)
        self.refresh()

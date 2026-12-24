"""Declarative component catalog shared by the inspector, renderer and generators."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Property:
    default: Any
    method: str = ""
    kind: str = "text"
    options: tuple[str, ...] = ()
    minimum: int = 0
    maximum: int = 10000
    description: str = ""


def integer(default, method="", minimum=0, maximum=10000):
    return Property(default, method, "int", minimum=minimum, maximum=maximum)


def flag(method="", default=False):
    return Property(default, method, "bool")


def choice(*options):
    return Property(options[0], kind="choice", options=options)


PAGED = {"QTabWidget", "QStackedWidget"}
PAGE_HOSTS = PAGED | {"QScrollArea"}
MANAGED = PAGE_HOSTS | {"QSplitter"}


GEOMETRY = {
    "左边": integer(0, minimum=-10000),
    "顶边": integer(0, minimum=-10000),
    "宽度": integer(100, minimum=1, maximum=8192),
    "高度": integer(32, minimum=1, maximum=8192),
}
COMMON = {
    "可视": flag("setVisible", True),
    "禁用": flag("setDisabled"),
    "提示文本": Property("", "setToolTip"),
}
LIMITS = {
    "最小宽度": integer(0, "setMinimumWidth", maximum=8192),
    "最小高度": integer(0, "setMinimumHeight", maximum=8192),
    "最大宽度": integer(16777215, "setMaximumWidth", 1, 16777215),
    "最大高度": integer(16777215, "setMaximumHeight", 1, 16777215),
    "伸缩比例": integer(0, maximum=1000),
}
APPEARANCE = {
    "字体": Property("", kind="font"),
    "文字颜色": Property("", kind="color"),
    "背景颜色": Property("", kind="color"),
    "样式表": Property(
        "", "setStyleSheet", "long", description="Qt 样式表 (QSS)，例如 border-radius: 6px;"
    ),
}
LAYOUT = {
    "布局": choice("自由布局", "水平布局", "垂直布局", "网格布局", "表单布局"),
    "边距": integer(12, maximum=500),
    "间距": integer(8, maximum=500),
    "网格列数": integer(2, minimum=1, maximum=100),
}
TITLE = Property("", "setText")
ITEMS = Property("", kind="long", description="每行一项。")
ICON = {"图标": Property("", kind="file"), "图标尺寸": integer(16, minimum=1, maximum=1024)}
TEXT_EVENTS = {
    "内容被改变": "textChanged",
    "文本可复制": "copyAvailable",
    "光标位置被改变": "cursorPositionChanged",
    "文本可重做": "redoAvailable",
    "选择文本": "selectionChanged",
    "文本可撤销": "undoAvailable",
}


@dataclass(frozen=True)
class Component:
    qt: str
    name: str
    icon: str
    size: tuple[int, int]
    fields: dict[str, Property] = field(default_factory=dict)
    events: dict[str, str] = field(default_factory=dict)
    group: str = "常用组件"
    container: bool = False
    # The classic file format only understands the original qtefun classes.
    legacy_wrapper: bool = False
    optional_wrapper: str = ""
    visual: bool = True
    hint: str = ""

    @property
    def properties(self):
        if not self.visual:
            return self.fields
        result = {**self.fields, **COMMON, **GEOMETRY, **LIMITS, **APPEARANCE}
        if self.container and self.qt not in MANAGED:
            result.update(LAYOUT)
        if self.qt == "QMainWindow":
            for key in ("左边", "顶边", "可视", "伸缩比例"):
                del result[key]
        return result

    def defaults(self, name):
        values = {k: p.default for k, p in self.properties.items()}
        if self.visual:
            values.update(宽度=self.size[0], 高度=self.size[1])
        if "标题" in values:
            values["标题"] = name
        return values


CATALOG: dict[str, Component] = {}


def register(component):
    if component.qt in CATALOG or any(c.name == component.name for c in CATALOG.values()):
        raise ValueError(f"组件已注册：{component.name}")
    CATALOG[component.qt] = component
    return component


register(
    Component(
        "QMainWindow",
        "主窗口",
        "window",
        (640, 420),
        {
            "标题": Property("", "setWindowTitle"),
            "图标": Property("", kind="file"),
            "固定大小": Property(
                False, kind="bool", description="预览和运行时固定为设计尺寸。仍可在画布上调整大小。"
            ),
        },
        {"创建完毕": ""},
        container=True,
        legacy_wrapper=True,
    )
)
register(
    Component(
        "QPushButton",
        "按钮",
        "button",
        (108, 34),
        {"标题": TITLE, "可选": flag("setCheckable"), "选中": flag("setChecked"), **ICON},
        {"被点击": "clicked", "被按下": "pressed", "被松开": "released", "选中状态切换": "toggled"},
        legacy_wrapper=True,
        hint="响应用户点击，双击创建点击事件。",
    )
)
register(
    Component(
        "QLabel",
        "标签",
        "label",
        (104, 28),
        {
            "标题": TITLE,
            "自动换行": flag("setWordWrap"),
            "对齐方式": choice("居左", "居中", "居右"),
            "图片": Property("", kind="file"),
            "缩放图片": flag("setScaledContents"),
        },
        {
            "被按下": "mousePressEvent",
            "被松开": "mouseReleaseEvent",
            "点击链接": "linkActivated",
            "鼠标在链接上停留": "linkHovered",
        },
        legacy_wrapper=True,
        hint="显示文字或图片。",
    )
)
register(
    Component(
        "QLineEdit",
        "单行编辑框",
        "input",
        (188, 34),
        {
            "内容": Property("", "setText"),
            "占位文本": Property("", "setPlaceholderText"),
            "密码模式": flag(),
            "只读": flag("setReadOnly"),
            "最大长度": integer(32767, "setMaxLength", 1, 1000000),
        },
        {
            "内容被改变": "textChanged",
            "回车键被按下": "returnPressed",
            "编辑完成": "editingFinished",
            "文本被编辑": "textEdited",
            "选择区域发生变化": "selectionChanged",
            "输入被拒绝": "inputRejected",
        },
        legacy_wrapper=True,
        hint="接收单行文字，也可作为密码框。",
    )
)
for qt, name, icon in [("QCheckBox", "复选框", "check"), ("QRadioButton", "单选框", "radio")]:
    events = {"选中状态切换": "toggled", "被点击": "clicked"}
    if qt == "QCheckBox":
        events["状态改变"] = "stateChanged"
    register(
        Component(
            qt,
            name,
            icon,
            (112, 28),
            {"标题": TITLE, "选中": flag("setChecked")},
            events,
            legacy_wrapper=True,
        )
    )
register(
    Component(
        "QComboBox",
        "组合框",
        "combo",
        (160, 32),
        {
            "可编辑": flag("setEditable"),
            "列表项": ITEMS,
            "当前索引": integer(0, "setCurrentIndex", -1),
        },
        {"选择改变": "currentIndexChanged", "文本改变": "currentTextChanged", "被激活": "activated"},
        optional_wrapper="组合框",
    )
)
register(
    Component(
        "QPlainTextEdit",
        "纯文本编辑框",
        "text",
        (220, 112),
        {
            "内容": Property("", "setPlainText", "long"),
            "只读": flag("setReadOnly"),
            "占位文本": Property("", "setPlaceholderText"),
        },
        {
            **TEXT_EVENTS,
            "块数量改变": "blockCountChanged",
            "被修改": "modificationChanged",
            "更新请求": "updateRequest",
        },
        legacy_wrapper=True,
    )
)
register(
    Component(
        "QTextEdit",
        "富文本编辑框",
        "rich",
        (220, 112),
        {"内容": Property("", "setText", "long"), "只读": flag("setReadOnly")},
        {**TEXT_EVENTS, "字符格式更改": "currentCharFormatChanged"},
        legacy_wrapper=True,
    )
)
register(
    Component(
        "QGroupBox",
        "分组框",
        "group",
        (260, 150),
        {"标题": Property("", "setTitle")},
        group="容器组件",
        container=True,
    )
)
register(
    Component(
        "QWidget",
        "容器",
        "box",
        (240, 140),
        {"页标题": Property("")},
        group="容器组件",
        container=True,
        legacy_wrapper=True,
    )
)
for qt, name, icon in [
    ("QSpinBox", "整数编辑框", "number"),
    ("QSlider", "滑块条", "slider"),
    ("QProgressBar", "进度条", "progress"),
]:
    fields = {
        "最小值": integer(0, "setMinimum", -1000000, 1000000),
        "最大值": integer(100, "setMaximum", -1000000, 1000000),
        "数值": integer(50 if qt != "QSpinBox" else 0, "setValue", -1000000, 1000000),
    }
    if qt == "QSpinBox":
        fields["显示微调按钮"] = flag(default=True)
    if qt == "QSlider":
        fields["方向"] = choice("水平", "垂直")
    register(
        Component(
            qt,
            name,
            icon,
            (160, 30),
            fields,
            {"数值改变": "valueChanged"},
            group="输入与显示",
            optional_wrapper=name if qt != "QProgressBar" else "",
        )
    )
register(
    Component(
        "QListWidget",
        "列表框",
        "list",
        (188, 130),
        {"列表项": ITEMS},
        {
            "项目被点击": "itemClicked",
            "项目被双击": "itemDoubleClicked",
            "当前项目已更改": "currentItemChanged",
            "当前行已更改": "currentRowChanged",
            "当前文本已更改": "currentTextChanged",
            "项目已更改": "itemChanged",
            "项目被鼠标进入": "itemEntered",
            "项目被鼠标按下": "itemPressed",
            "选中项目已更改": "itemSelectionChanged",
        },
        group="数据组件",
        legacy_wrapper=True,
    )
)
register(
    Component(
        "QTreeWidget",
        "树形框",
        "tree",
        (220, 150),
        {"表头": Property("名称", kind="long", description="每行一个列名。"), "列表项": ITEMS},
        {
            "已单击项目": "itemClicked",
            "当前项目已更改": "currentItemChanged",
            "项目已激活": "itemActivated",
            "项目已更改": "itemChanged",
            "项目已折叠": "itemCollapsed",
            "项目已展开": "itemExpanded",
            "项目已按下": "itemPressed",
            "选择已更改": "itemSelectionChanged",
            "项目被双击": "itemDoubleClicked",
            "已输入的项目": "itemEntered",
        },
        group="数据组件",
        legacy_wrapper=True,
    )
)
register(
    Component(
        "QTableWidget",
        "表格",
        "table",
        (300, 160),
        {
            "表头": Property("名称\n内容", kind="long", description="每行一个列名。"),
            "行数": integer(3, "setRowCount", 0, 10000),
            "只读": flag(),
            "整行选择": flag(),
            "单选": flag(),
            "交替行色": flag(),
            "显示行号": flag(default=True),
            "显示网格": flag(default=True),
            "列宽模式": choice("手动调整", "均分宽度", "适应内容", "末列填满"),
            "行高": Property(0, kind="int", maximum=500, description="设为 0 使用系统默认行高。"),
            "单元格": Property("", kind="long", description="行之间换行，同一行用制表符分列。"),
        },
        {
            "单元格被点击": "cellClicked",
            "单元格被双击": "cellDoubleClicked",
            "单元格改变": "cellChanged",
            "选中项目已更改": "itemSelectionChanged",
        },
        group="数据组件",
        legacy_wrapper=True,
    )
)
register(
    Component(
        "QTimer",
        "时钟",
        "timer",
        (0, 0),
        {
            "周期": integer(1000, "setInterval", 1, 2147483647),
            "单次": flag("setSingleShot"),
            "自动启动": flag(default=True),
        },
        {"周期事件": "timeout"},
        group="非可视组件",
        visual=False,
        hint="按间隔触发事件，周期单位为毫秒。",
    )
)

register(
    Component(
        "QDoubleSpinBox",
        "小数编辑框",
        "number",
        (154, 32),
        {
            "小数位": integer(2, "setDecimals", 0, 6),
            "显示微调按钮": flag(default=True),
            "前缀": Property("", "setPrefix"),
            "后缀": Property("", "setSuffix"),
            "最小值": Property(0.0, "setMinimum", "float", minimum=-1000000, maximum=1000000),
            "最大值": Property(100.0, "setMaximum", "float", minimum=-1000000, maximum=1000000),
            "数值": Property(0.0, "setValue", "float", minimum=-1000000, maximum=1000000),
        },
        {"数值改变": "valueChanged"},
        group="输入与显示",
        optional_wrapper="小数编辑框",
    )
)
register(
    Component(
        "QDateEdit",
        "日期编辑框",
        "calendar",
        (154, 32),
        {
            "日期": Property("2000-01-01", kind="date", description="日期格式 YYYY-MM-DD"),
            "默认今天": Property(False, kind="bool", description="每次打开窗口时自动使用系统日期。"),
            "显示格式": Property("yyyy-MM-dd", "setDisplayFormat"),
            "弹出日历": flag("setCalendarPopup", True),
        },
        {"日期改变": "dateChanged", "编辑完成": "editingFinished"},
        group="输入与显示",
        optional_wrapper="日期编辑框",
    )
)
register(
    Component(
        "QTimeEdit",
        "时间编辑框",
        "timer",
        (154, 32),
        {
            "时间": Property("12:00:00", kind="time", description="时间格式 HH:mm:ss"),
            "显示格式": Property("HH:mm:ss", "setDisplayFormat"),
        },
        {"时间改变": "timeChanged", "编辑完成": "editingFinished"},
        group="输入与显示",
        optional_wrapper="时间编辑框",
    )
)
register(
    Component(
        "QKeySequenceEdit",
        "快捷键编辑框",
        "keyboard",
        (178, 34),
        {"快捷键": Property("", description="如 Ctrl+K")},
        {"快捷键改变": "keySequenceChanged", "编辑完成": "editingFinished"},
        group="输入与显示",
        optional_wrapper="快捷键编辑框",
    )
)
register(
    Component(
        "QTextBrowser",
        "文本浏览框",
        "rich",
        (224, 128),
        {"内容": Property("", "setHtml", "long")},
        {"点击链接": "anchorClicked", "内容被改变": "textChanged"},
        group="输入与显示",
    )
)
register(
    Component(
        "QLCDNumber",
        "数码显示框",
        "number",
        (132, 54),
        {"位数": integer(5, "setDigitCount", 1, 99), "显示值": Property("123", "display")},
        {"溢出": "overflow"},
        group="输入与显示",
    )
)
register(
    Component(
        "QFrame", "分割线", "minus", (170, 8), {"方向": choice("水平", "垂直")}, group="输入与显示"
    )
)
register(
    Component(
        "QTabWidget",
        "选项卡",
        "tabs",
        (360, 230),
        {"当前页": integer(0, maximum=500)},
        {"页面改变": "currentChanged", "标签被点击": "tabBarClicked"},
        group="容器组件",
        container=True,
        hint="单击页签切换设计页面。右键添加新页面。",
        optional_wrapper="选择夹",
    )
)
register(
    Component(
        "QStackedWidget",
        "堆叠窗口",
        "copy",
        (320, 200),
        {"当前页": integer(0, maximum=500)},
        {"页面改变": "currentChanged"},
        group="容器组件",
        container=True,
        hint="从组件树选择页面进行设计，当前页决定启动页面。",
    )
)
register(
    Component(
        "QSplitter",
        "分割器",
        "layout",
        (340, 172),
        {"方向": choice("水平", "垂直")},
        {"分割位置改变": "splitterMoved"},
        group="容器组件",
        container=True,
    )
)
register(
    Component(
        "QScrollArea",
        "滚动容器",
        "scroll",
        (274, 184),
        {"自动调整大小": flag("setWidgetResizable", True)},
        group="容器组件",
        container=True,
        hint="在内容页设置最小宽度和高度。",
    )
)

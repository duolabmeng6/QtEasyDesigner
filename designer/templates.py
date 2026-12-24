"""Editable starter projects. Nothing is written until the user chooses Save."""

from designer.core.document import Document, Node


def login():
    doc = Document.new("登录窗口")
    root = doc.root
    root.props.update(标题="用户登录", 宽度=480, 高度=408, 固定大小=True, 背景颜色="#ffffff")
    heading = "color: #18263d; font-size: 23px; font-weight: 700;"
    sub = "color: #748399; font-size: 13px;"
    text = "color: #38465c; font-size: 13px; font-weight: 600;"
    field = """QLineEdit { color: #18263d; background-color: #ffffff; font-size: 14px;
    border: 1px solid #ced7e3; border-radius: 6px; padding: 0 10px; }
QLineEdit:focus { border: 1px solid #2863db; }"""

    def add(qt, name, rect, **values):
        node = Node.create(qt, name, **values)
        node.rect = rect
        root.children.append(node)
        return node

    add("QLabel", "标题标签", (48, 29, 384, 36), 标题="欢迎回来", 样式表=heading)
    add("QLabel", "说明标签", (48, 67, 384, 23), 标题="请输入账号和密码登录", 样式表=sub)
    add("QLabel", "账号标签", (48, 110, 384, 22), 标题="账号", 样式表=text)
    add("QLineEdit", "账号编辑框", (48, 137, 384, 40), 占位文本="用户名或邮箱", 样式表=field)
    add("QLabel", "密码标签", (48, 195, 384, 22), 标题="密码", 样式表=text)
    add(
        "QLineEdit",
        "密码编辑框",
        (48, 222, 384, 40),
        占位文本="请输入密码",
        密码模式=True,
        样式表=field,
    )
    add(
        "QCheckBox",
        "记住账号",
        (48, 276, 150, 26),
        标题="记住账号",
        样式表="color: #526079; font-size: 13px;",
    )
    btn = add(
        "QPushButton",
        "登录按钮",
        (48, 322, 384, 44),
        标题="登录",
        样式表="""QPushButton { background: #2863db; color: white; border: none;
    border-radius: 6px; font-size: 15px; font-weight: 600; }
QPushButton:hover { background: #1952cb; }
QPushButton:pressed { background: #174ab7; }""",
    )
    btn.events["被点击"] = "登录按钮被点击"
    return doc

"""Per-project Python selection and non-destructive, cancellable repair."""

import sys

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from designer.core.document import DesignError
from designer.runtime.python_env import (
    BUILTIN,
    PACKAGE,
    EnvironmentTask,
    candidates,
    default_python,
    environment_root,
    find_uv,
    normalize,
    python_issue,
)
from designer.ui.widgets import ChoiceBox, label


class PythonDialog(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.setWindowTitle("项目 Python 环境")
        self.setMinimumWidth(520)
        self.resize(600, 340)
        self.directory = owner.canvas.directory
        self.executable = owner.configured_python() or owner.executable()
        self.info = None
        self.task = EnvironmentTask(self)
        self.task.finished.connect(self.checked)
        self.task.progress.connect(self.message)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        layout.addWidget(label("运行环境", "heading"))
        folder = label(
            str(self.directory) if owner.page.project else "新窗口 · 首次保存后应用到工程目录",
            "secondary",
        )
        folder.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        folder.setWordWrap(True)
        layout.addWidget(folder)
        self.choices = ChoiceBox()
        self.choices.setAccessibleName("可用 Python")
        self.choices.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.choices.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.choices.setMinimumHeight(34)
        self.found = list(candidates(self.directory))
        default = default_python()
        title = "内置 Python" if default == BUILTIN else "当前 Python"
        self.choices.addItem(f"推荐  ·  {title} {sys.version.split()[0]}  ·  已包含 PySide6", default)
        for path in dict.fromkeys([self.executable, *self.found]):
            if path and path != default:
                prefix = "已配置" if path == self.executable else "检测到"
                self.choices.addItem(f"{prefix}  ·  {path}", path)
        self.choices.addItem("手动指定解释器…", "")
        layout.addWidget(self.choices)

        group = QHBoxLayout()
        self.path = QLineEdit()
        self.path.setObjectName("pythonPath")
        self.path.setMinimumHeight(32)
        self.path.setPlaceholderText("输入 Python 可执行文件或虚拟环境目录")
        self.browse = QPushButton("浏览…")
        self.browse.clicked.connect(self.pick)
        group.addWidget(self.path, 1)
        group.addWidget(self.browse)
        layout.addLayout(group)
        self.result = label("")
        self.result.setObjectName("pythonResult")
        self.result.setWordWrap(True)
        self.result.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.result.setMinimumHeight(48)
        layout.addWidget(self.result)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setFixedHeight(4)
        self.progress.hide()
        layout.addWidget(self.progress)
        prompt = label(
            "一键修复会直接使用推荐环境。创建独立环境会安装 PySide6，不改动系统或工程文件。请只使用可信的 Python。",
            "secondary",
        )
        prompt.setWordWrap(True)
        layout.addWidget(prompt)
        layout.addStretch()

        bottom = QHBoxLayout()
        self.repair_button = QPushButton("创建独立环境…")
        self.repair_button.setToolTip("用可用的 Python 或 uv 创建隔离环境，并安装 PySide6")
        self.repair_button.clicked.connect(self.repair)
        self.recommend = QPushButton("一键修复")
        self.recommend.setToolTip("直接切换到推荐环境并检测，无需下载或修改原有环境")
        self.recommend.clicked.connect(self.restore)
        self.cancel = QPushButton("取消")
        self.cancel.clicked.connect(self.reject)
        self.confirm = QPushButton("检测并使用")
        self.confirm.setObjectName("primary")
        self.confirm.clicked.connect(self.apply)
        self.confirm.setDefault(True)
        bottom.addWidget(self.recommend)
        bottom.addWidget(self.repair_button)
        bottom.addStretch()
        bottom.addWidget(self.cancel)
        bottom.addWidget(self.confirm)
        layout.addLayout(bottom)
        self.choices.setCurrentIndex(max(0, self.choices.findData(self.executable)))
        self.choices.currentIndexChanged.connect(self.select)
        self.path.textEdited.connect(self.manual)
        self.select()

    def message(self, text, state=""):
        self.result.setProperty("state", state)
        self.result.setText(text)
        self.result.style().unpolish(self.result)
        self.result.style().polish(self.result)

    def select(self):
        value = self.choices.currentData()
        self.path.setText(value if value != BUILTIN else "随设计器运行 · 无需另装 Python")
        self.path.setReadOnly(value == BUILTIN)
        if not value:
            self.path.setFocus()
        self.update_result(value)

    def manual(self, text):
        self.choices.blockSignals(True)
        self.choices.setCurrentIndex(self.choices.count() - 1)
        self.choices.blockSignals(False)
        self.path.setReadOnly(False)
        self.update_result(normalize(text))

    def update_result(self, value):
        issue = python_issue(value)
        self.confirm.setEnabled(not issue)
        self.recommend.setEnabled(value != default_python() or self.executable != default_python())
        if issue:
            self.message(issue, "error")
        elif value == default_python():
            self.message(
                "设计器环境已就绪，可直接运行生成的窗口。需要其他第三方库时，请选择自己的 Python。",
                "ok",
            )
        else:
            self.message("运行前自动检查依赖。也可点击「一键修复」立即切换到推荐环境。")

    def pick(self):
        start = self.directory
        if sys.platform == "win32":
            pattern = "Python 解释器 (python*.exe py.exe pypy*.exe)"
        else:
            pattern = "Python 解释器 (python python3 python3.* pypy3)"
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 Python 可执行文件",
            str(start),
            pattern,
            options=QFileDialog.Option.DontResolveSymlinks,
        )
        if path:
            self.path.setText(path)
            self.manual(path)

    def selected(self):
        return self.choices.currentData() or normalize(self.path.text())

    def busy(self, flag):
        for widget in (
            self.path,
            self.choices,
            self.confirm,
            self.browse,
            self.repair_button,
            self.recommend,
        ):
            widget.setEnabled(not flag)
        self.progress.setVisible(flag)
        self.cancel.setText("停止" if flag else "取消")
        if not flag:
            self.update_result(self.selected())

    def restore(self):
        self.choices.setCurrentIndex(0)
        self.apply()

    def apply(self):
        path = self.selected()
        if issue := python_issue(path):
            self.message(issue, "error")
            return
        self.busy(True)
        self.task.check(path)

    def repair(self):
        base = self.selected()
        if base == BUILTIN or python_issue(base):
            base = next((p for p in self.found if p != BUILTIN and not python_issue(p)), "")
        uv = "" if base else find_uv()
        if not base and not uv:
            answer = QMessageBox.question(
                self,
                "没有找到外部 Python",
                "推荐环境可以直接运行。若要建立独立环境，请安装 Python 或 uv。现在打开 Python 官方下载页吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl("https://www.python.org/downloads/"))
            return
        try:
            root = environment_root(self.directory)
            source = base or f"{uv}（下载 Python 3.15）"
            prompt = QMessageBox.question(
                self,
                "创建独立环境",
                f"将使用以下程序创建新的独立环境，并联网安装 {PACKAGE}。请确认该程序可信。\n\n{source}\n\n保存位置\n{root}\n\n检测通过后才会切换，已有文件会保留。继续吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if prompt != QMessageBox.StandardButton.Yes:
                return
            self.busy(True)
            self.task.repair(root, base, uv)
        except (OSError, DesignError) as exc:
            self.busy(False)
            self.message(str(exc), "error")

    def checked(self, info):
        self.busy(False)
        if info.error:
            self.message(info.error, "error")
            return
        self.info = info
        self.executable = info.executable
        self.accept()

    def reject(self):
        if self.task.active:
            self.task.cancel()
            return
        super().reject()

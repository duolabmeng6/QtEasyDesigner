from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from designer.ui.widgets import label


def confirm_diff(owner, plan):
    dialog = QDialog(owner)
    dialog.setWindowTitle("核对文件变更")
    dialog.resize(760, 520)
    layout = QVBoxLayout(dialog)
    notice = label("\n".join(plan.notices))
    notice.setWordWrap(True)
    layout.addWidget(notice)
    diff = QPlainTextEdit(plan.diff() or "磁盘上的业务文件将保持不变。")
    diff.setReadOnly(True)
    diff.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    layout.addWidget(diff)
    actions = QDialogButtonBox()
    cancel = actions.addButton("取消", QDialogButtonBox.ButtonRole.RejectRole)
    cancel.setDefault(True)
    actions.addButton("确认保存", QDialogButtonBox.ButtonRole.AcceptRole)
    actions.accepted.connect(dialog.accept)
    actions.rejected.connect(dialog.reject)
    layout.addWidget(actions)
    return dialog.exec() == QDialog.DialogCode.Accepted


def editor_settings(owner):
    dlg = QDialog(owner)
    dlg.setWindowTitle("PyCharm 联动")
    dlg.setMinimumWidth(510)
    layout = QFormLayout(dlg)
    spin = QSpinBox()
    spin.setRange(0, 65535)
    spin.setSpecialValueText("未启用")
    spin.setValue(owner.port)
    command = QLineEdit(owner.settings.value("editor", ""))
    command.setPlaceholderText("PyCharm 可执行文件路径，可留空")

    def browse():
        file, _ = QFileDialog.getOpenFileName(dlg, "选择 PyCharm 启动器")
        if file:
            command.setText(file)

    pick = QPushButton("浏览…")
    pick.clicked.connect(browse)
    line = QHBoxLayout()
    line.addWidget(command)
    line.addWidget(pick)
    layout.addRow("本地插件端口", spin)
    layout.addRow("命令行启动器", line)
    layout.addRow(label("优先使用本地插件。连接失败时，使用启动器的 --line 参数。", "secondary"))
    actions = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    actions.accepted.connect(dlg.accept)
    actions.rejected.connect(dlg.reject)
    layout.addRow(actions)
    if dlg.exec():
        owner.port = spin.value()
        owner.settings.setValue("port", owner.port)
        owner.settings.setValue("editor", command.text().strip())


def editor_fallback(owner, path, line):
    dialog = QMessageBox(owner)
    dialog.setWindowTitle("定位业务代码")
    dialog.setTextFormat(Qt.TextFormat.PlainText)
    dialog.setText(f"未连接到 PyCharm，请在编辑器中打开第 {line} 行。\n{path}")
    copy = dialog.addButton("复制位置", QMessageBox.ButtonRole.ActionRole)
    folder = dialog.addButton("打开所在目录", QMessageBox.ButtonRole.ActionRole)
    setup = dialog.addButton("配置 PyCharm", QMessageBox.ButtonRole.ActionRole)
    dialog.addButton("关闭", QMessageBox.ButtonRole.RejectRole)
    dialog.exec()
    if dialog.clickedButton() is copy:
        QApplication.clipboard().setText(f"{path}:{line}")
    elif dialog.clickedButton() is folder:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))
    elif dialog.clickedButton() is setup:
        owner.configure_editor()

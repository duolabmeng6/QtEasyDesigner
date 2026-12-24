import errno
import os
import sys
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

from designer.core.document import DesignError
from designer.runtime.editors import PYCHARM, VSCODE, find_editor, launcher
from designer.ui.widgets import ChoiceBox, label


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
    dlg.setWindowTitle("代码编辑器")
    dlg.setMinimumWidth(540)
    layout = QFormLayout(dlg)
    layout.setSpacing(12)
    layout.setContentsMargins(20, 20, 20, 20)
    kind = ChoiceBox()
    kind.addItems([PYCHARM, VSCODE])
    kind.setCurrentText(owner.editor_kind)
    layout.addRow("默认编辑器", kind)
    spin = QSpinBox()
    spin.setRange(0, 65535)
    spin.setSpecialValueText("未启用")
    spin.setValue(owner.port)
    command = QLineEdit()
    command.setObjectName("editorPath")
    commands = {
        PYCHARM: owner.settings.value("editor", ""),
        VSCODE: owner.settings.value("vscode", ""),
    }

    def browse():
        start = "/Applications" if sys.platform == "darwin" else ""
        file, _ = QFileDialog.getOpenFileName(dlg, f"选择 {kind.currentText()} 启动器", start)
        if file:
            command.setText(file)

    pick = QPushButton("浏览…")
    pick.clicked.connect(browse)
    auto = QPushButton("自动查找")
    line = QHBoxLayout()
    line.addWidget(command)
    line.addWidget(pick)
    line.addWidget(auto)
    layout.addRow("启动器", line)
    layout.addRow("PyCharm 插件端口", spin)
    tip = label("", "secondary")
    tip.setWordWrap(True)
    tip.setMinimumHeight(50)
    layout.addRow(tip)

    def discover():
        found = find_editor(kind.currentText())
        if found:
            command.setText(found)
        else:
            tip.setText(f"没有找到 {kind.currentText()}。可手动指定应用程序或命令行启动器。")

    def change(value):
        command.setText(commands[value])
        layout.setRowVisible(spin, value == PYCHARM)
        command.setPlaceholderText("留空自动查找 " + value)
        if value == VSCODE:
            tip.setText(
                "用 VS Code 的 --goto 直接定位事件。支持选择 Visual Studio Code.app、Code.exe 或 code 启动器，无需插件。"
            )
        else:
            tip.setText("优先使用本地 PyCharm 插件。未启用或连接失败时，使用启动器的 --line 参数。")

    def save():
        selected = kind.currentText()
        name = command.text().strip()
        resolved = launcher(selected, name)
        if name and (
            not resolved or not Path(resolved).is_file() or not os.access(resolved, os.X_OK)
        ):
            tip.setText(f"找不到可执行的 {selected} 启动器，请重新选择或留空自动查找。")
            return
        owner.editor_kind = selected
        owner.port = spin.value()
        owner.settings.setValue("port", owner.port)
        owner.settings.setValue("editorKind", selected)
        for k, key in [(PYCHARM, "editor"), (VSCODE, "vscode")]:
            owner.settings.setValue(key, commands[k].strip())
        owner.refresh_editor()
        dlg.accept()

    command.textChanged.connect(lambda s: commands.__setitem__(kind.currentText(), s))
    kind.currentTextChanged.connect(change)
    auto.clicked.connect(discover)
    change(kind.currentText())
    actions = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    actions.accepted.connect(save)
    actions.rejected.connect(dlg.reject)
    layout.addRow(actions)
    return dlg.exec() == QDialog.DialogCode.Accepted


def editor_fallback(owner, path, line):
    dialog = QMessageBox(owner)
    dialog.setWindowTitle("定位业务代码")
    dialog.setTextFormat(Qt.TextFormat.PlainText)
    dialog.setText(f"未能启动 {owner.editor_kind}。请在编辑器中打开第 {line} 行。\n{path}")
    copy = dialog.addButton("复制位置", QMessageBox.ButtonRole.ActionRole)
    folder = dialog.addButton("打开所在目录", QMessageBox.ButtonRole.ActionRole)
    setup = dialog.addButton("配置编辑器", QMessageBox.ButtonRole.ActionRole)
    dialog.addButton("关闭", QMessageBox.ButtonRole.RejectRole)
    dialog.exec()
    if dialog.clickedButton() is copy:
        QApplication.clipboard().setText(f"{path}:{line}")
    elif dialog.clickedButton() is folder:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))
    elif dialog.clickedButton() is setup and owner.configure_editor():
        opened = owner.editor.external(
            Path(path), line, owner.editor_command(), owner.editor_kind, prompt=False
        )
        if not opened:
            owner.notify(f"未能启动编辑器，请在 {Path(path).name} 第 {line} 行查看事件。")


def access_denied(exc):
    return (
        sys.platform == "darwin"
        and isinstance(exc, OSError)
        and (
            isinstance(exc, PermissionError) or exc.errno in (errno.EACCES, errno.EPERM, errno.EROFS)
        )
    )


def project_access(owner, directory, operation, *, write=False):
    """Only retry the affected project I/O step after a successful native selection."""
    try:
        return operation()
    except OSError as exc:
        if not access_denied(exc):
            raise
        if not folder_access(owner, directory, str(exc), write=write):
            return None
    try:
        return operation()
    except OSError as exc:
        raise DesignError(f"无法访问工程文件，请检查文件权限或另存到可用目录。\n{exc}") from exc


def folder_access(owner, directory, error="", *, write=True):
    """Use a user-selected native folder and let macOS handle its own access prompt."""
    directory = Path(directory)
    dialog = QMessageBox(owner)
    dialog.setWindowTitle("项目文件夹权限")
    dialog.setTextFormat(Qt.TextFormat.PlainText)
    dialog.setText(("无法访问工程目录。\n" if error else "选择要访问的工程目录。\n") + str(directory))
    dialog.setInformativeText(
        "在系统选择框中选中项目所在文件夹。如曾拒绝访问，请到「系统设置 → 隐私与安全性 → 文件与文件夹」允许 QtEasyDesigner 访问对应位置。只读磁盘或同步盘上还需检查文件权限。"
    )
    if error:
        dialog.setDetailedText(error)
    select = dialog.addButton("选择文件夹…", QMessageBox.ButtonRole.AcceptRole)
    settings = dialog.addButton("打开系统设置", QMessageBox.ButtonRole.ActionRole)
    dialog.addButton("取消", QMessageBox.ButtonRole.RejectRole)
    dialog.exec()
    if dialog.clickedButton() is settings:
        QDesktopServices.openUrl(
            QUrl("x-apple.systempreferences:com.apple.preference.security?Privacy_FilesAndFolders")
        )
    elif dialog.clickedButton() is select:
        selected = QFileDialog.getExistingDirectory(owner, "选择项目所在文件夹", str(directory))
        if selected:
            folder = Path(selected)
            if error and folder.resolve() != directory.resolve():
                owner.notify("所选目录与原工程不一致，未重试。")
                return False
            try:
                with os.scandir(folder) as items:
                    next(items, None)
                if write and not os.access(folder, os.W_OK):
                    raise PermissionError("该目录不可写，请选择有写入权限的目录。")
            except OSError as exc:
                QMessageBox.warning(owner, "目录仍然不可用", str(exc))
                return False
            owner.settings.setValue("lastDir", str(folder))
            owner.notify(f"可访问项目目录 {folder}")
            return True
    return False

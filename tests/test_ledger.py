"""Exercise the editable sample through its generated widgets and signal bindings."""

import csv
import importlib
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import QMessageBox

from designer.project.storage import Project

SAMPLE = Path(__file__).parents[1] / "examples" / "轻记账"


@pytest.fixture
def ledger(qtbot, tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(SAMPLE))
    module = importlib.import_module("app_记账本")
    warnings = []
    buttons = QMessageBox.StandardButton
    dialog = SimpleNamespace(
        StandardButton=buttons,
        question=lambda *args: buttons.No,
        warning=lambda owner, title, text: warnings.append((title, text)),
    )
    monkeypatch.setattr(module, "QMessageBox", dialog)

    def start():
        window = module.MainWin(database=tmp_path / "数据" / "账本.sqlite3")
        qtbot.addWidget(window)
        window.show()
        return window

    return start, dialog, warnings


def test_ledger_add_edit_reload_filter_delete(qtbot, ledger, tmp_path):
    start, dialog, warnings = ledger
    w = start()
    assert w.空白提示.isVisible() and not w.导出按钮.isEnabled()
    w.保存按钮.click()
    assert "大于 0" in w.输入提示.text()
    w.金额输入.setValue(38.50)
    w.分类输入.setCurrentText("  ")
    w.保存按钮.click()
    assert "分类" in w.输入提示.text()
    w.分类输入.setCurrentText("餐饮")
    w.备注输入.setText("午餐")
    qtbot.keyClick(w.备注输入, Qt.Key.Key_Return)
    assert w.结余金额.text() == "¥ -38.50"
    w.收入选择.click()
    w.金额输入.setValue(12000)
    w.保存按钮.click()
    assert w.收入金额.text() == "¥ 12,000.00"
    assert w.结余金额.text() == "¥ 11,961.50"
    w.明细表格.selectRow(1)
    w.编辑按钮.click()
    assert w.金额输入.value() == 38.5
    w.金额输入.setValue(36.50)
    w.保存按钮.click()
    assert w.明细表格.rowCount() == 2
    w.close()

    w = start()
    assert w.结余金额.text() == "¥ 11,963.50"
    w.上月按钮.click()
    assert not w.明细表格.rowCount()
    w.本月按钮.click()
    assert w.日期输入.date() == QDate.currentDate()
    w.搜索框.setText("午餐")
    assert w.明细表格.rowCount() == 1 and not w.删除按钮.isEnabled()
    assert w.结余金额.text() == "¥ 11,963.50"
    dialog_path = tmp_path / "明细.csv"
    w.写出明细(dialog_path)
    with dialog_path.open(encoding="utf-8-sig") as f:
        header, row = list(csv.reader(f))
    assert len(header) == 5 and row[1:] == ["支出", "餐饮", "午餐", "36.50"]
    w.明细表格.selectRow(0)
    w.删除按钮.click()
    assert w.明细表格.rowCount() == 1
    dialog.question = lambda *args: dialog.StandardButton.Yes
    w.删除按钮.click()
    assert w.空白提示.isVisible()
    w.搜索框.clear()
    assert w.明细表格.rowCount() == 1 and w.结余金额.text() == "¥ 12,000.00"
    assert not warnings


def test_ledger_month_boundary_cents_csv_and_stale_edit(ledger, tmp_path):
    start, _, warnings = ledger
    w = start()
    w.金额输入.setValue(0.29)
    w.日期输入.setDate(QDate(2024, 2, 29))
    w.分类输入.setCurrentText("自定义")
    w.备注输入.setText("=2+3")
    w.保存按钮.click()
    assert w.支出金额.text() == "¥ 0.29" and w.月份 == QDate(2024, 2, 1)
    w.下月按钮.click()
    assert w.支出金额.text() == "¥ 0.00"
    w.上月按钮.click()
    path = tmp_path / "二月.csv"
    w.写出明细(path)
    assert "自定义,'=2+3,0.29" in path.read_text(encoding="utf-8-sig")
    other = start()
    other.切换月份(w.月份)
    for win in (w, other):
        win.明细表格.selectRow(0)
        win.编辑按钮.click()
    w.金额输入.setValue(0.31)
    w.保存按钮.click()
    other.金额输入.setValue(0.30)
    other.保存按钮.click()
    assert warnings[0][0] == "账本已更新"
    assert other.支出金额.text() == "¥ 0.31"


def test_ledger_is_a_reopenable_designer_project(tmp_path):
    target = tmp_path / "同步盘 工程"
    target.mkdir()
    for ext in ("*.py", "*.json"):
        for source in SAMPLE.glob(ext):
            shutil.copyfile(source, target / source.name)
    project, doc = Project.open(target / "记账本.json")
    assert set(doc.handlers()) <= project.application().methods.keys()
    before = project.app.read_bytes()
    plan = Project.plan(doc, project.path, project)
    assert project.app.name not in plan.changes
    doc.root.props["标题"] = "我的账本"
    Project.plan(doc, project.path, project).commit()
    assert project.app.read_bytes() == before

"""轻记账。界面和信号绑定由 QtEasyDesigner 生成，业务逻辑保存在本文件。"""

import csv
import io
import sqlite3
import sys
from contextlib import closing, contextmanager
from decimal import Decimal
from pathlib import Path

from bind_记账本 import 窗口基类
from PySide6.QtCore import QDate, QIODevice, QSaveFile, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QShortcut
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox, QTableWidgetItem

支出分类 = ["餐饮", "交通", "购物", "居家", "休闲", "医疗", "教育", "其他"]
收入分类 = ["工资", "奖金", "兼职", "理财", "报销", "其他"]
# 更新和删除前检查原始数据，避免两个窗口同时操作时覆盖对方的修改。
原记录 = "WHERE id=? AND day=? AND category=? AND note=? AND cents=?"


@contextmanager
def 连接数据库(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day TEXT NOT NULL, category TEXT NOT NULL, note TEXT NOT NULL,
            cents INTEGER NOT NULL CHECK(cents != 0))""")
        db.execute("CREATE INDEX IF NOT EXISTS entries_day ON entries(day)")
        yield db


def 元(分):
    return f"{Decimal(分) / 100:,.2f}"


def 安全文本(text):
    # 防止表格软件把用户输入的分类或备注当成公式。
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


class MainWin(窗口基类):
    def __init__(self, database=None):
        if database is None:
            folder = QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.AppLocalDataLocation
            )
            database = Path(folder) / "账本.sqlite3"
        self.账本路径 = Path(database)
        super().__init__()

    def 初始化(self):
        self.正在编辑 = None
        self.本月记录 = []
        self.筛选结果 = []
        self.搜索框.setClearButtonEnabled(True)
        self.分类输入.lineEdit().setMaxLength(24)
        self.明细表格.setWordWrap(False)
        self.明细表格.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        self.金额输入.setKeyboardTracking(False)
        for field in (self.日期输入, self.分类输入):
            arrow = QLabel("▾", field)
            arrow.setGeometry(field.width() - 23, 0, 20, field.height())
            arrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
            arrow.setStyleSheet("color:#5c766d; background:transparent;")
            arrow.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        QShortcut("Ctrl+Return", self, activated=self.保存记录)
        QShortcut("Ctrl+F", self, activated=self.搜索框.setFocus)
        self.选择支出()
        self.回到本月()
        self.金额输入.setFocus()
        self.金额输入.selectAll()

    def 上一月(self):
        self.切换月份(self.月份.addMonths(-1))

    def 下一月(self):
        self.切换月份(self.月份.addMonths(1))

    def 回到本月(self):
        self.切换月份(QDate.currentDate())

    def 切换月份(self, date):
        self.输入提示.clear()
        self.月份 = QDate(date.year(), date.month(), 1)
        self.月份标题.setText(self.月份.toString("yyyy 年 MM 月"))
        self.上月按钮.setEnabled(self.月份 > QDate(1752, 9, 1))
        self.下月按钮.setEnabled(self.月份 < QDate(9999, 12, 1))
        if not self.正在编辑:
            today = QDate.currentDate()
            current = QDate(today.year(), today.month(), 1)
            self.日期输入.setDate(today if self.月份 == current else self.月份)
        self.读取账本()

    def 读取账本(self):
        month = self.月份.toString("yyyy-MM")
        try:
            with 连接数据库(self.账本路径) as db:
                self.本月记录 = db.execute(
                    "SELECT id, day, category, note, cents FROM entries "
                    "WHERE day BETWEEN ? AND ? ORDER BY day DESC, id DESC",
                    (month + "-01", month + "-31"),
                ).fetchall()
        except (OSError, sqlite3.Error) as exc:
            self.本月记录 = []
            self.刷新明细()
            self.空白提示.setText("账本暂时无法读取，请点击「本月」重试")
            for label in (self.收入金额, self.支出金额, self.结余金额):
                label.setText("—")
            self.数据库错误(exc)
            return
        income = sum(row[-1] for row in self.本月记录 if row[-1] > 0)
        expense = -sum(row[-1] for row in self.本月记录 if row[-1] < 0)
        self.收入金额.setText("¥ " + 元(income))
        self.支出金额.setText("¥ " + 元(expense))
        self.结余金额.setText("¥ " + 元(income - expense))
        self.刷新明细()

    def 数据库错误(self, exc):
        QMessageBox.warning(
            self, "账本操作失败", f"请检查文件权限或关闭占用账本的程序。\n{self.账本路径}\n\n{exc}"
        )

    def 切换类型(self, 收入):
        self.收入选择.setChecked(收入)
        self.支出选择.setChecked(not 收入)
        choices = 收入分类 if 收入 else 支出分类
        if self.分类输入.itemText(0) != choices[0]:
            self.分类输入.clear()
            self.分类输入.addItems(choices)
        self.保存按钮.setText("保存修改" if self.正在编辑 else ("保存收入" if 收入 else "保存支出"))
        self.输入提示.clear()

    def 选择支出(self):
        self.切换类型(False)

    def 选择收入(self):
        self.切换类型(True)

    def 重置录入(self):
        self.正在编辑 = None
        self.录入标题.setText("记一笔")
        self.重置按钮.setText("清空")
        self.金额输入.setValue(0)
        self.备注输入.clear()
        self.选择支出()
        self.分类输入.setCurrentIndex(0)
        self.分类输入.setEditText(支出分类[0])
        self.金额输入.setFocus()
        self.金额输入.selectAll()

    def 保存记录(self):
        self.金额输入.interpretText()
        amount = int(Decimal(str(self.金额输入.value())) * 100)
        category = self.分类输入.currentText().strip()
        if amount <= 0 or not category:
            self.输入提示.setText("请输入大于 0 的金额" if amount <= 0 else "请选择或输入分类")
            (self.金额输入 if amount <= 0 else self.分类输入).setFocus()
            return
        date = self.日期输入.date()
        cents = amount if self.收入选择.isChecked() else -amount
        values = (date.toString("yyyy-MM-dd"), category, self.备注输入.text().strip(), cents)
        try:
            with 连接数据库(self.账本路径) as db:
                if self.正在编辑:
                    change = db.execute(
                        "UPDATE entries SET day=?, category=?, note=?, cents=? " + 原记录,
                        values + self.正在编辑,
                    )
                else:
                    db.execute(
                        "INSERT INTO entries(day, category, note, cents) VALUES(?,?,?,?)", values
                    )
        except (OSError, sqlite3.Error) as exc:
            self.数据库错误(exc)
            return
        if self.正在编辑 and not change.rowcount:
            self.冲突()
            return
        verb = "已修改" if self.正在编辑 else "已保存"
        self.重置录入()
        self.搜索框.clear()
        self.切换月份(date)
        self.日期输入.setDate(date)
        self.输入提示.setText(f"{verb} · {'收入' if cents > 0 else '支出'} ¥ {元(amount)}")

    def 刷新明细(self):
        word = self.搜索框.text().strip().casefold()
        self.筛选结果 = [
            row for row in self.本月记录 if word in row[2].casefold() or word in row[3].casefold()
        ]
        table = self.明细表格
        table.clearSelection()
        table.setRowCount(len(self.筛选结果))
        for row, (_, day, category, note, cents) in enumerate(self.筛选结果):
            signed = ("+" if cents > 0 else "−") + 元(abs(cents))
            for col, value in enumerate((day[5:].replace("-", " / "), category, note or "—", signed)):
                item = QTableWidgetItem(value)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item.setToolTip(value)
                if col == 3:
                    item.setForeground(QColor("#08785e" if cents > 0 else "#ba5139"))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                table.setItem(row, col, item)
        table.scrollToTop()
        self.空白提示.setVisible(not self.筛选结果)
        self.空白提示.setText("没有匹配的记录" if word else "还没有收支记录\n在左侧保存第一笔账单")
        count = len(self.筛选结果)
        self.明细提示.setText(f"找到 {count} 笔 · 汇总显示全月" if word else f"共 {count} 笔")
        self.导出按钮.setEnabled(bool(count))
        self.更新操作()

    def 当前记录(self):
        rows = self.明细表格.selectionModel().selectedRows()
        return self.筛选结果[rows[0].row()] if rows else None

    def 更新操作(self):
        selected = bool(self.明细表格.selectedItems())
        self.编辑按钮.setEnabled(selected)
        self.删除按钮.setEnabled(selected)

    def 编辑记录(self):
        record = self.当前记录()
        if not record:
            return
        self.正在编辑 = record
        _, date, category, note, cents = record
        self.录入标题.setText("编辑记录")
        self.重置按钮.setText("取消")
        self.切换类型(cents > 0)
        self.金额输入.setValue(abs(cents) / 100)
        self.日期输入.setDate(QDate.fromString(date, "yyyy-MM-dd"))
        self.分类输入.setCurrentText(category)
        self.备注输入.setText(note)
        self.金额输入.setFocus()
        self.金额输入.selectAll()

    def 冲突(self):
        QMessageBox.warning(self, "账本已更新", "该记录已被修改或删除，请重新选择。")
        self.重置录入()
        self.读取账本()

    def 删除记录(self):
        record = self.当前记录()
        if not record:
            return
        _, day, category, _, cents = record
        answer = QMessageBox.question(
            self,
            "删除记录",
            f"确定删除 {day} 的这笔「{category}」记录吗？\n金额 {元(abs(cents))} 元",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            with 连接数据库(self.账本路径) as db:
                deleted = db.execute("DELETE FROM entries " + 原记录, record).rowcount
        except (OSError, sqlite3.Error) as exc:
            self.数据库错误(exc)
            return
        if not deleted:
            self.冲突()
            return
        if record == self.正在编辑:
            self.重置录入()
        self.读取账本()
        self.输入提示.setText("已删除 1 笔记录")

    def 打开目录(self):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.账本路径.parent))):
            QMessageBox.information(self, "本地账本", str(self.账本路径))

    def 导出明细(self):
        chooser = QFileDialog(self, "导出当前明细")
        chooser.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        chooser.setNameFilter("CSV 文件 (*.csv)")
        chooser.setDefaultSuffix("csv")
        chooser.selectFile("轻记账-" + self.月份.toString("yyyy-MM") + ".csv")
        if chooser.exec():
            path = chooser.selectedFiles()[0]
            if not path.lower().endswith(".csv"):
                QMessageBox.warning(self, "导出失败", "请使用 .csv 扩展名。")
                return
            self.写出明细(path)

    def 写出明细(self, path):
        buf = io.StringIO(newline="")
        writer = csv.writer(buf)
        writer.writerow(("日期", "类型", "分类", "备注", "金额（元）"))
        for _, date, category, note, cents in self.筛选结果:
            writer.writerow(
                (
                    date,
                    "收入" if cents > 0 else "支出",
                    安全文本(category),
                    安全文本(note),
                    f"{Decimal(abs(cents)) / 100:.2f}",
                )
            )
        data = buf.getvalue().encode("utf-8-sig")
        file = QSaveFile(str(path))
        if (
            not file.open(QIODevice.OpenModeFlag.WriteOnly)
            or file.write(data) != len(data)
            or not file.commit()
        ):
            QMessageBox.warning(self, "导出失败", file.errorString())
            return
        self.明细提示.setText(f"已导出 {len(self.筛选结果)} 笔记录")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("轻记账")
    window = MainWin()
    window.show()
    sys.exit(app.exec())

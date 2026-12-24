# QtEasyDesigner · 自动生成，请在设计器中编辑 · c71416c2d406300a1e3e6b9b35468463085ce69b1248b66c7a699e886bd1c8fa
import ui_记账本
from PySide6.QtWidgets import QMainWindow


class 窗口基类(QMainWindow):
    def __init__(self):
        super().__init__()
        self.ui = ui_记账本.Ui_MainWindow()
        self.ui.setupUi(self)
        self.记账本 = self
        self.标志 = self.ui.标志
        self.应用名 = self.ui.应用名
        self.说明 = self.ui.说明
        self.上月按钮 = self.ui.上月按钮
        self.月份标题 = self.ui.月份标题
        self.下月按钮 = self.ui.下月按钮
        self.本月按钮 = self.ui.本月按钮
        self.结余卡片 = self.ui.结余卡片
        self.结余说明 = self.ui.结余说明
        self.结余金额 = self.ui.结余金额
        self.结余图示 = self.ui.结余图示
        self.收入卡片 = self.ui.收入卡片
        self.收入说明 = self.ui.收入说明
        self.收入金额 = self.ui.收入金额
        self.收入图示 = self.ui.收入图示
        self.支出卡片 = self.ui.支出卡片
        self.支出说明 = self.ui.支出说明
        self.支出金额 = self.ui.支出金额
        self.支出图示 = self.ui.支出图示
        self.录入面板 = self.ui.录入面板
        self.录入标题 = self.ui.录入标题
        self.重置按钮 = self.ui.重置按钮
        self.支出选择 = self.ui.支出选择
        self.收入选择 = self.ui.收入选择
        self.金额标题 = self.ui.金额标题
        self.金额输入 = self.ui.金额输入
        self.日期标题 = self.ui.日期标题
        self.分类标题 = self.ui.分类标题
        self.日期输入 = self.ui.日期输入
        self.分类输入 = self.ui.分类输入
        self.备注标题 = self.ui.备注标题
        self.备注输入 = self.ui.备注输入
        self.输入提示 = self.ui.输入提示
        self.保存按钮 = self.ui.保存按钮
        self.明细面板 = self.ui.明细面板
        self.明细标题 = self.ui.明细标题
        self.搜索框 = self.ui.搜索框
        self.导出按钮 = self.ui.导出按钮
        self.明细表格 = self.ui.明细表格
        self.空白提示 = self.ui.空白提示
        self.明细提示 = self.ui.明细提示
        self.账本按钮 = self.ui.账本按钮
        self.编辑按钮 = self.ui.编辑按钮
        self.删除按钮 = self.ui.删除按钮
        self.ui.上月按钮.clicked.connect(self.上一月)
        self.ui.下月按钮.clicked.connect(self.下一月)
        self.ui.本月按钮.clicked.connect(self.回到本月)
        self.ui.重置按钮.clicked.connect(self.重置录入)
        self.ui.支出选择.clicked.connect(self.选择支出)
        self.ui.收入选择.clicked.connect(self.选择收入)
        self.ui.备注输入.returnPressed.connect(self.保存记录)
        self.ui.保存按钮.clicked.connect(self.保存记录)
        self.ui.搜索框.textChanged.connect(self.刷新明细)
        self.ui.导出按钮.clicked.connect(self.导出明细)
        self.ui.明细表格.cellDoubleClicked.connect(self.编辑记录)
        self.ui.明细表格.itemSelectionChanged.connect(self.更新操作)
        self.ui.账本按钮.clicked.connect(self.打开目录)
        self.ui.编辑按钮.clicked.connect(self.编辑记录)
        self.ui.删除按钮.clicked.connect(self.删除记录)
        self.初始化()

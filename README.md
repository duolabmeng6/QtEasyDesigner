# QtEasyDesigner 2.0 · 中文窗口设计器

用拖放和属性面板设计 PySide6 窗口，点 **运行** 就能试用。桌面版内置了生成窗口需要的 Python 和 Qt。可在 PyCharm 或 VS Code 中继续编写事件。

[下载 Windows x64](https://github.com/duolabmeng6/QtEasyDesigner/releases/download/v2.0.0-alpha.3/QtEasyDesigner.exe) · [下载 macOS 26 通用包](https://github.com/duolabmeng6/QtEasyDesigner/releases/download/v2.0.0-alpha.3/QtEasyDesigner_MacOS-universal2.zip) · [Alpha 3 说明](https://github.com/duolabmeng6/QtEasyDesigner/releases/tag/v2.0.0-alpha.3) · [历史版本](https://github.com/duolabmeng6/QtEasyDesigner/releases)

![在设计器中编辑轻记账的保存事件](images/designer-ledger.png)

[登录窗口](images/designer-light.png) · [深色工作区](images/designer-dark.png) · [轻记账工程和运行效果](examples/轻记账/) · [设计原理与开发指南](docs/architecture.md)

## 下载后直接试用

1. 在 Windows 打开 EXE，在 Mac 解压后将应用放入“应用程序”。测试版没有开发者发行证书签名和公证，请核对下载来源。Mac 通用包包含 Intel 和 Apple 芯片两种架构，部分依赖要求 macOS 26。
2. 打开默认登录模板，点 **运行** 或按 **Ctrl+R**，Mac 用 **⌘R**。未保存的窗口会在临时目录生成并运行，停止后清理，不改变原设计的保存状态。
3. 用 **F5** 随时预览界面。打开工程和预览都不会执行项目代码。已有工程运行前会先保存，首次使用某个入口和解释器时需要确认可信。**Shift+F5** 停止运行。
4. 试用完整项目时，将 [轻记账](examples/轻记账/) 里的 JSON 和三个 Python 文件放在同一目录，打开 `记账本.json` 后点击运行。账本使用本地 SQLite，可以按月查账、编辑、搜索和导出 CSV。

## 自动排查与修复

点击右下角的 Python 状态、运行输出里的 **修复环境**，或进入 **设置 → Python 环境与修复**。选择会按工程目录保存在本机。

| 遇到的问题 | 设计器会怎么处理 |
| --- | --- |
| 旧设置误选了 JSON、Python 源文件或已被移走的程序 | 拦截无效路径，运行时自动使用推荐环境并记录切换原因。无需给 JSON 或脚本增加执行权限 |
| 外部 Python 无法启动、版本过低或无法加载 PySide6 | 执行业务代码之前切换到推荐环境。业务开始后即使报错也不会自动再运行，避免重复写入 |
| 希望直接恢复默认设置 | **一键修复** 切回桌面版的内置环境，源码版切回启动设计器的 Python，无需下载 |
| 项目使用了额外的第三方库 | 输入可信的 Python 可执行文件或虚拟环境目录，点 **检测并使用**。内置环境仅提供生成窗口所需的依赖和部分标准库 |
| 需要独立 Python 环境 | 选择 **创建独立环境**，确认后用外部 Python 创建环境并安装 PySide6 Essentials。只有 uv 时可用 uv 下载 Python 3.15。环境保存在本机应用数据目录，通过检测后才切换，可以取消 |

没有手动配置的已保存工程会优先识别 `.venv`、`venv` 和 `env`，再使用推荐环境。检测不会运行项目脚本，也不会从报错中猜测包名并自动下载。使用外部解释器时，业务依赖由项目自己管理。

**macOS 文件夹权限**　第一次访问桌面、文稿、下载、网络卷或外接存储时，macOS 可能要求授权。遇到拒绝访问，可在 **设置 → 项目文件夹权限** 重新选中原目录。也可前往 **系统设置 → 隐私与安全性 → 文件与文件夹** 核对访问权限。同步盘需已下载到本机并允许写入。只读文件可另存到可写目录。

## 从源码启动

推荐 Python 3.15 和 PySide6 6.12.1。源码支持 Python 3.12 至 3.15，需要可用的图形桌面。Linux 用户请安装中文字体，例如 Noto Sans CJK SC。

```shell
git clone --branch preview/2.0 --recurse-submodules https://github.com/duolabmeng6/QtEasyDesigner.git
cd QtEasyDesigner
uv sync --locked --python 3.15
uv run --locked python QtEasyDesigner.py
```

已有仓库可执行 `git submodule update --init --recursive` 补齐子模块。GitHub 自动生成的源码压缩包不含子模块，建议按上面的命令克隆。使用现有 Python 虚拟环境时，也可执行以下命令。

```shell
python -m pip install PySide6==6.12.1
python QtEasyDesigner.py
```

- 无参数打开可编辑的登录窗口模板，首次保存前不会写入工程。模板只演示界面和事件，没有认证或联网逻辑。登录模板默认开启“固定大小”，可以选中主窗口关闭。
- `python QtEasyDesigner.py --blank` 直接新建空白窗口。
- `python QtEasyDesigner.py "项目目录/启动窗口.json"` 打开已有设计，也可以传入对应的 `ui_*.py`、`bind_*.py` 或 `app_*.py`。一次传入多个路径会打开多个标签页。
- `python app.py` 使用相同入口。源码版可以使用当前 Python 启动项目。

## 第一次做一个能点的窗口

1. 在默认模板中选中蓝色登录按钮，按 **F2** 将标题改为“打招呼”。按 **F5** 预览窗口并试试输入框。预览不保存工程，也不导入业务代码。
2. 按 **Ctrl+S** 保存为 `登录窗口.json`。建议为每个项目使用独立目录。目录可以有空格，文件名应为合法 Python 标识符。
3. 双击按钮，或按 **F6**，进入 `app_登录窗口.py` 的 `登录按钮被点击` 方法。将其中的 `pass` 替换为以下两行，保留方法缩进。

```python
    def 登录按钮被点击(self, *args):
        账号 = self.账号编辑框.内容.strip()
        self.登录按钮.标题 = f"你好，{账号}" if 账号 else "请先输入账号"
```

4. 在外部编辑器保存文件，回到设计器点击工具栏的 **运行**。也可以按 **Ctrl+R** 或 **Ctrl+F5**。如提示业务文件已更新，核对差异。首次运行会让你确认项目和解释器是否可信。
5. 在账号栏输入“小明”，点击按钮，按钮文字会变为“你好，小明”。按 **Shift+F5** 停止。再改一次窗口尺寸、保存、运行，刚写的方法仍会生效。

也可在项目目录直接执行 `python app_登录窗口.py`。程序输出和错误会显示在“运行输出”面板或当前终端。

## 设计操作

| 想做的事 | 操作 |
| --- | --- |
| 选取组件 | 搜索中文、拼音、首字母或 Qt 类名，例如 `按钮`、`anniu`、`an`、`QPushButton`。点击星标收藏 |
| 添加控件 | 双击组件、拖到画布，或先选中组件再拖出尺寸。按 Esc 回到选择工具 |
| 选中和移动 | 框选或按住 Ctrl 点选。方向键微调 1 像素，Shift 加速到 10 像素。按住 Alt 暂停吸附 |
| 缩放和平移 | Ctrl 加滚轮缩放，Ctrl+0 适应画布。空格加拖动或中键拖动平移 |
| 对齐和分布 | 同一自由布局下，先选基准控件，再多选其他控件。等距分布至少需要三个控件 |
| 设置容器 | 在组件树中拖动层级，或直接将新控件放到容器里。可用水平、垂直、网格和表单布局。解除布局后可手工调整位置 |
| 编辑页面 | 单击选项卡或从组件树选择页面。设计时切换页面不会改变运行时的“当前页”，页码从 0 开始 |
| 查找或锁定 | Ctrl+F 搜索组件树。眼睛和锁只影响当前设计视图。改变运行时显示请编辑“可视”属性 |
| 编辑属性 | 右侧按属性、事件和样式分类。多选可批量编辑共有属性。选择一行后点重置按钮恢复默认值 |
| 绑定事件 | 在事件页选择已有方法或输入新方法名。右侧加号可创建方法，箭头跳转到已有方法。清空绑定会保留手写代码 |
| 管理工作区 | Ctrl+N 新建、Ctrl+O 打开、Ctrl+W 关闭当前标签页。Ctrl+Z 撤销，Ctrl+Shift+Z 重做。面板可停靠或浮动，使用“视图”菜单恢复布局 |

组件箱含 28 种组件，覆盖文本、输入、列表、树、表格、分页、滚动、分割容器和非可视时钟等。时钟在程序运行时才会启动。工作区可跟随系统或切换深浅色，主题不会改写设计的样式表。

## 在 VS Code 或 PyCharm 编写业务代码

**设置 → 代码编辑器** 可以选择默认编辑器。**F4** 打开业务入口，双击组件或按 **F6** 跳到事件方法。找不到启动器时可复制文件位置和行号。

- **VS Code** 使用 `--goto` 定位到事件行，无需安装插件。设计器会尝试查找常见安装位置和 PATH。也可选择 Mac 上的 `Visual Studio Code.app`、Windows 的 `Code.exe` 或 `code` 启动器。
- **PyCharm** 可以选择应用或填写本机插件端口。配置了端口时优先通知插件，连接失败再尝试启动器的 `--line` 参数。旧插件仍可使用 `文件路径=...` 和 `port=...` 参数启动设计器。

[历史 PyCharm 插件下载](https://github.com/duolabmeng6/QtEasyDesigner/releases/download/0.0.56/QtEasyDesigner.IDE.jar) 的兼容性取决于 IDE 版本。使用命令行启动器无需安装插件。

## 每个窗口的文件

| 文件 | 用途 | 维护方式 |
| --- | --- | --- |
| `登录窗口.json` | 窗口、组件、布局、属性、事件和稳定 ID | 设计器保存 |
| `ui_登录窗口.py` | 原生 PySide6 界面和布局 | 自动生成 |
| `bind_登录窗口.py` | 窗口基类、组件引用、信号绑定和时钟启动 | 自动生成 |
| `app_登录窗口.py` | 入口类 `MainWin` 和事件方法 | 在外部编辑器中维护。设计器只补齐缺少的方法 |
| `qtefun/` | [中文组件库](https://github.com/duolabmeng6/qtefun) 的运行源码 | 中文模式首次保存时复制，已有目录会保留 |

中文模式可用 `self.登录按钮.标题`，也能直接用 `self.ui.登录按钮.setText(...)`。新建中文工程还支持组合框、整数编辑框、小数编辑框、滑块条、日期编辑框、时间编辑框、快捷键编辑框和选项卡的中文接口，例如 `self.组合框1.现行选中项 = 1`。已有工程缺少相应封装时，继续使用原生 Qt 控件，设计器不会覆盖已有的组件库。没有中文封装的组件直接引用 Qt 对象。选择“文件 → 新建原生 PySide6 窗口”后，所有控件都使用 Qt 接口，无需 qtefun。

组件名与显示标题独立。修改组件名不会重写已有业务方法中的引用，请在外部编辑器中同步修改。另存为会调整图标、图片属性的相对路径，图片文件和手写代码的其他依赖仍由项目维护。

## 兼容旧项目与恢复

- 原版三文件工程直接打开时进入兼容模式。普通保存继续使用原格式，保留业务方法，按原标记更新生成区。若需要容器布局或新版控件，选择“文件 → 另存为新版工程”，使用新文件名并保留原件。
- 旧版自动迁移适用于标准 `MainWin(主窗口)` 模板及可识别的控件。未知组件、损坏的 JSON、Python 语法错误、缺失标记或生成区混入手写逻辑会给出诊断。建议先在副本中核对。
- 保存会检查磁盘变化。若在外部编辑器修改过入口，设计器读取磁盘最新版并显示变更提示。手改的生成文件可能会重新生成，请先核对差异。确认期间再次发生修改会取消本次写入。
- 最近一次保存涉及的旧文件放在同目录的 `.qted-窗口名.backup`。若发现 `.qted-窗口名.pending`，重新打开设计文件并按提示恢复。发现额外文件或外部修改时会中止恢复，请保留目录并人工核对。备份只保存最近一次涉及的文件，建议用 Git 管理长期历史。

## 开发和打包

```shell
uv sync --locked --group build --group legacy
uv run --locked python QtEasyDesigner.py test
uv run --locked python -m pytest -q
uv run --locked ruff check designer tests QtEasyDesigner.py app.py
uv run --locked ruff format --check designer tests QtEasyDesigner.py app.py
```

`test` 以离屏方式启动真实主窗口，在临时目录保存并重新读取登录窗口，检查中文运行库，并在独立进程里实例化生成的窗口、点击按钮并校验中文输出。成功输出 `app run success`。自动化测试使用仓库旧版样例的临时副本。

GitHub Actions 并行构建 Windows x64 和 macOS 通用包，运行设计器和 qtefun 测试后分别验证打包程序的内置和外部解释器，示例仅作为源码提供。macOS 包在 Intel Mac 上构建，适用于 macOS 26，包含 Intel 和 Apple 芯片两种架构。

在目标操作系统上构建桌面程序。Windows 和 Linux 使用 `uv run --locked --group build pyinstaller QtEasyDesigner_window.spec`，macOS 使用 `uv run --locked --group build pyinstaller QtEasyDesigner_mac.spec`。产物在 `dist/`。请在对应平台运行产物并传入 `test` 验证打包结果。

经典界面保留在源码中，可通过 `uv run --locked --group legacy python QtEasyDesigner.py --legacy` 启动，需要完整子模块 [pyefun](https://github.com/duolabmeng6/pyefun)、[qtefun](https://github.com/duolabmeng6/qtefun) 和 [qtAutoUpdateApp](https://github.com/duolabmeng6/qtAutoUpdateApp)。经典版沿用原保存逻辑，建议只在副本中对照使用。

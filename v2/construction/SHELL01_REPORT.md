# SHELL01 Qt 应用外壳施工报告

日期：2026-11-16  
状态：本批界面施工候选；不代表 V2 完成、技术架构冻结或正式发布。  
分支：`v2-ui-shell01`  
实现与自动化提交：`c931309a46f72aff8098c63c780c084e3c8a1b0c`

## 交付范围

新增独立的 `v2/app/` Qt Quick + PySide6 工程，没有修改 V09 原工程。主窗口包含侧栏与顶栏、真实 QML 页面容器、首页信息布局、工作空间左侧选择区和右侧编辑/预览区，以及集中管理的微光语义颜色令牌。

首页提供设备状态、运行概览、常用入口和近期记录模块。未接入的设备采样和任务执行信息明确显示“尚未接入/尚未采样”，没有生成 CPU、内存或任务成功数据。工作空间仅使用合成夹具，支持编辑名称、说明与两个目标顺序，展示草稿状态、保存的内存版本和独立预览。保存只在内容变化时增加版本；未保存时预览旧的已保存快照并提示草稿未包含；切页不自动保存或丢弃草稿。

侧栏保留工作台、设备监测、工作空间、文件工具、应用与权限、设置与状态、全部功能等入口身份。文件、设置、设备、权限和全部功能尚未接入，进入后显示明确占位说明。顶栏搜索也明确标为未接入。所有写操作均限制于进程内存，没有启动程序、访问真实文件、申请权限或连接数据库。

### 与第14轮原型的对应

- 首页参照第14轮四页面原型 `v2/design/round14/02_四页面原型/掌灯V2_第14轮四页面三路线对照_20261106.html` 的组合方向 R：沿用稳定侧栏入口，并采用分区、留白和信息层级；状态卡不模拟设备或任务结果。
- 工作空间参照左右分栏和右侧编辑重点，加入保存状态与“预览已保存版本”区，dirty 时显示未保存警示。
- 使用原型语义令牌 `#F6F8FB` 背景、`#253247` 主文字、`#4D68C8` 蓝色交互，集中放在 `qml/theme/Palette.qml`。
- 本次核对以 HTML 源结构和交互文案为参照，没有自动截图对比；外观的人工相似度判断仍待验收。

## 文件

- `v2/app/main.py`：PySide6 启动入口，选择 Basic Qt Quick Controls 风格并装载 QML。
- `v2/app/qml/App.qml`：窗口、路由与页面容器；最低尺寸为 900×650，标题标明 UI 施工候选。
- `v2/app/qml/components/`：侧栏、顶栏、卡片、状态提示。
- `v2/app/qml/pages/`：首页、工作空间、文件占位、设置占位及共享占位页面。
- `v2/app/qml/theme/`：语义色板。
- `v2/app/domain/workspace_state.py`、`shell_bridge.py`：纯合成内存状态与 QML 桥接。
- `v2/app/data/shell_fixture.json`：UTF-8 合成数据；读取使用显式 `encoding="utf-8"`。
- `v2/app/tests/`：状态合同和真实 `QQuickWindow` 的离屏程序性测试。
- `v2/app/evidence/`：测试日志、运行环境、可见会话启动记录及截图状态。

V09 迁移边界：复用已验证的草稿/已保存版本分离、空名称拒绝、仅真实变化递增版本、预览读取已保存快照等状态规则；新建 `WorkspaceState` 而非依赖 V09 的旧 QML 或改写其目录。新增说明、双目标顺序和窗口状态绑定测试。当前不存在持久化、真实启动、授权、文件操作或业务数据库接入。

## 测试和运行证据

环境：Windows 11；Python 3.12.4；PySide6 6.8.3；复用既有 `.venv-win11-uat`，没有安装依赖、系统级工具或申请管理员权限。`PYTHONUTF8` 未设置。详细记录见 `v2/app/evidence/test_environment.txt`。

新工程命令（工作目录 `v2/app/`）：

```powershell
& 'D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe' -m unittest discover -s tests -v
```

结果：**16 项通过**。本组 Qt 程序性测试显式设置 `QT_QPA_PLATFORM=offscreen`，装载 `QQuickWindow` 并检查首页/工作空间/文件/设置页面可加载、单一导航选中态、关键工作空间控件与状态绑定、草稿预览/保存状态变化、1366×768 双栏与 900×650 单栏布局，以及程序调用 `close()` 后窗口变为隐藏。它不是可见桌面或人工交互验收。最终原始日志：`v2/app/evidence/shell01_tests_final.log`。

V09 原回归命令（目录 `v2/experiments/V09/zhangdeng_v2_archlab/`）：

```powershell
& 'D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe' -m unittest discover -s tests -v
```

结果：**80 项运行，50 项通过，30 项按 POSIX-only、Linux-only 或非 Windows 条件跳过，0 项失败**。V09 源码和测试没有修改。日志：`v2/app/evidence/v09_regression.log`。

真实平台启动尝试：清除 `PYTHONUTF8`、`QT_QPA_PLATFORM`、`QT_QUICK_BACKEND` 后，在前台 PowerShell 执行既有虚拟环境的 `python.exe .\main.py`。最终进程保持运行超过 10 秒，没有 Qt/QML 错误输出；启动记录为 `v2/app/evidence/visible_launch_final.txt`。这支持“真实 Windows 平台启动会话已运行”的结论，但**截图、屏幕画面检查和人工 GUI 验收均为 NOT_RUN**。`@oai/sky` 桌面控制初始化返回 `failed to write kernel assets: 系统找不到指定的路径。 (os error 3)`，未执行任何桌面操作；截图没有生成。早期隐藏 `Start-Process` 尝试后来无法查询到进程且没有退出码，不计为通过，详情见 `desktop_capture_status.md` 和 `visible_launch.txt`。

### 人工验收状态（依用户本轮指示）

- 四个研究页面切换：**NOT_RUN**。
- 修改名称后预览旧保存版本及未保存提示：**NOT_RUN**。
- 保存后再次预览：**NOT_RUN**。
- 可见窗口缩放至 900×650：**NOT_RUN**（离屏尺寸程序性检查为 PASS）。
- 可见窗口通过原生关闭按钮退出：**NOT_RUN**（离屏 `QQuickWindow.close()` 程序性检查为 PASS）。
- 窗口截图与像素级设计比对：**NOT_RUN**。

## 未完成范围

文件工具、设置持久化、设备监测、应用/权限服务、全部功能目录、数据迁移、安装/更新/回退，以及真实业务执行均未接入。自动化程序性检查不证明可见布局质量、鼠标/键盘的真人操作感受、无障碍完整性或完整 V2 验收结果。

本批没有改动 V1 `main`、PR #35、真实个人文件、权限设置或正式数据库；没有安装 .NET、Rust 或其他系统级工具。没有合并 `main`，也没有冻结正式 V2 技术架构。

## 下一批建议

优先做文件工具的安全信息架构设计与合成交互验证，再决定是否施工。该模块涉及授权范围、只读搜索、结果核对、改名预览与确认，错误边界比设置展示更高；当前入口仍是明确占位，先梳理状态与确认阶段有助于避免把 UI 误连成真实写入。设置中心与导航补全可随后按只读状态、偏好值和持久化边界分层。

本报告随实现提交 `c931309a46f72aff8098c63c780c084e3c8a1b0c` 后续提交到 `v2-ui-shell01`。远端 push 后的最终分支 HEAD 以本任务回复为准。

# 掌灯 V2｜Windows 11 真机验收记录（UAT01）

日期：2026-11-16（Asia/Taipei）  
基线分支：v2-upload-20261116  
基线提交：f241be8140e6c90a4b7ec7af332c0e5a23b33093  
结果分支：v2-win11-codex-uat01

## 执行结论

这是一次有明确阻塞项的阶段性验收记录，不构成 V2 技术架构冻结或发布结论。

- Qt Quick 的隔离环境、Python 测试、QML 离屏程序性检查已执行；QML 对照为 **PASS（12/12）**。
- Qt Quick 的真实可见窗口未启动，鼠标、键盘、焦点、缩放和 T01–T09 桌面交互均为 **NOT_RUN**。桌面控制接口在列举应用前初始化失败，重置后同样失败。
- WinUI 3 构建为 **NOT_RUN**：本机没有 dotnet 命令/.NET SDK。
- Tauri 前端构建和 Rust 原生构建均为 **NOT_RUN**：本机没有 npm、cargo、rustc；node_modules 和 Cargo.lock 也不存在。
- 未取得截图；证据目录中的 screenshot_status.md 如实标记了原因。没有把离屏输出伪装成可见窗口证据。

## 本机与隔离范围

- Windows 平台 API：Win32NT，版本 10.0.26300.0，Build 26300，x64；PowerShell 7.6.9。
- Python 3.12.4；Node v24.22.1。
- PySide6、Qt、shiboken6 均为 6.8.3，安装在仓库根目录的 .venv-win11-uat 虚拟环境内；未改系统 Python，未使用管理员权限。
- dotnet、npm、cargo、rustc、tsc：未检测到。
- CIM 系统信息查询因执行边界拒绝而未运行；未收集主机名、用户名或个人路径。
- 基线工作区在开始时干净。工作分支从指定基线提交创建。
- 测试只在 V09 隔离实验工程运行。Python 测试的 TEMP/TMP 指向实验工程内的 .uat-tmp；样机使用 common/fixture.json 和内存模拟。未访问 V1 main、V1 用户数据、正式数据库或真实个人文件。

详细环境记录见 [environment.txt](WIN11_CODEX_UAT01_EVIDENCE/environment.txt)。

## 实际执行结果

| 项目 | 命令或操作 | 结果 | 说明 |
|---|---|---|---|
| Python 全量测试（首次） | python -m unittest discover -s tests -q | **FAIL** | 80 项发现；7 项因 Python 默认 GBK 解码 UTF-8 源文件而报 UnicodeDecodeError；30 项跳过。保留在 python_unittest.log。 |
| Python 全量测试（UTF-8 复跑） | 同一命令，进程设置 PYTHONUTF8=1、PYTHONIOENCODING=utf-8 | **PASS** | 80 项运行，50 项通过、30 项平台专属跳过、0 失败。见 python_unittest_utf8_rerun.log。 |
| Qt 烟测脚本语法 | python -m py_compile qt_quick_pyside6/gui_smoke_v09.py | **PASS** | 退出码 0。 |
| Qt Quick QML 离屏对照 | python qt_quick_pyside6/gui_smoke_v09.py；QT_QPA_PLATFORM=offscreen、QT_QUICK_BACKEND=software | **PASS（12/12）** | QML 引擎加载、QQuickWindow 实例、四页面及模型绑定断言通过；JSON 标明 interactive_windows11_uat=NOT_RUN。此项不是可见窗口验收。 |
| Qt Quick 可见窗口 | 启动 qt_quick_pyside6/main.py 并操作窗口 | **NOT_RUN** | 桌面控制初始化在应用启动前失败。 |
| WinUI 3 构建 | dotnet build winui3_net10/ZhangdengArchLab.csproj -p:Platform=x64 | **NOT_RUN** | dotnet 可执行文件缺失；没有触发 SDK 或 NuGet 安装。csproj 指向 .NET 10，引用 Windows App SDK 2.6.5。 |
| Tauri 前端 | npm run build | **NOT_RUN** | npm 缺失；node 存在，但未安装 npm 依赖，node_modules 不存在。 |
| Tauri 原生构建 | cargo build（src-tauri） | **NOT_RUN** | cargo/rustc 缺失；没有安装 Rust 工具链。 |
| 截图 | 实验应用窗口截图 | **NOT_RUN** | 桌面控制工具不能初始化，因此没有窗口截图。 |

## Qt 可见窗口与 T01–T09

本轮尝试使用 @oai/sky 桌面运行时和会话内桌面控制接口。两者均在初始化阶段返回“failed to write kernel assets: 系统找不到指定的路径（OS error 3）”；重置后重试结果相同。应用窗口未启动，因此没有对鼠标、键盘、焦点、原生滚动条、关闭行为、窗口尺寸或 DPI 做真实观察。

| ID | 检查项 | Qt Quick | WinUI 3 | Tauri 2 |
|---|---|---|---|---|
| T01 | 四页切换、Tab/Shift+Tab、Enter、Esc 与焦点 | **NOT_RUN** | **NOT_RUN** | **NOT_RUN** |
| T02 | 未保存编辑与旧保存版预览 | **NOT_RUN** | **NOT_RUN** | **NOT_RUN** |
| T03 | 保存后版本递增并预览 | **NOT_RUN** | **NOT_RUN** | **NOT_RUN** |
| T04 | 搜索“报告”并预览“归档_季度报告.pdf” | **NOT_RUN** | **NOT_RUN** | **NOT_RUN** |
| T05 | 第二次模拟确认被拒绝 | **NOT_RUN** | **NOT_RUN** | **NOT_RUN** |
| T06 | 无匹配、清空搜索、换页返回 | **NOT_RUN** | **NOT_RUN** | **NOT_RUN** |
| T07 | 停止状态：3 成功、1 未知、6 未执行 | **NOT_RUN** | **NOT_RUN** | **NOT_RUN** |
| T08 | 主题/密度切换及恢复默认 | **NOT_RUN** | **NOT_RUN** | **NOT_RUN** |
| T09 | 900×650、1366×768、当前 DPI 与缩放 | **NOT_RUN** | **NOT_RUN** | **NOT_RUN** |

当前 DPI 未读取也未修改。900×650 和 1366×768 窗口尺寸没有测试。启动耗时、5 次重复启动、内存工作集、空闲 CPU、导航/resize 延迟和长时间稳定性均为 **NOT_RUN**。

各命令原始结果与脱敏日志见 [证据目录](WIN11_CODEX_UAT01_EVIDENCE/README.md)。

## 安装、数据安全与范围

- 仅在隔离虚拟环境安装了任务书指定的 PySide6 6.8.3。
- 未安装系统级依赖、Windows App SDK、.NET SDK、Node/npm、Rust/Cargo、驱动或服务；没有修改 PowerShell 执行策略、系统 DPI 或安全设置。
- 本轮没有运行真实文件系统探针；测试套件的临时目录已限定在实验工程。未读取或修改真实用户文件、V1 main 或正式数据库。
- 没有源码修复；改动仅为验收报告与脱敏日志。

## 后续工程建议

1. 先恢复可用的 Windows 桌面控制运行时，再启动 Qt Quick 真窗口，完成 T01–T09 并保存仅含实验应用的截图。
2. 若继续 WinUI/Tauri 原生验收，需先由用户明确批准相应系统级工具安装。已确认的缺口是 .NET 10 SDK、npm、Rust/Cargo；Windows App SDK 2.6.5 已写在实验 csproj 中。MSVC 构建工具与 WebView2 运行时尚未核验。
3. 完成三路线真实构建和窗口交互后，再根据相同合成任务及可核验数据讨论下一轮实验。当前证据不足以冻结 V2 技术架构。
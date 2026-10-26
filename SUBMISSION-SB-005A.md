# SB-005A 交付说明

## 施工范围

以 `SB-004C-FIX-01` schema v9 版本为基线，增加按需桌面窗口枚举、用户确认后的单窗口前台切换，以及工作空间中已登记应用的现有窗口匹配。保留 V0.1–V0.4 原有功能；本批没有进行数据库 schema 迁移。

## 新增模块

- `src/super_brain/windowing.py`：窗口与进程身份类型、标题筛选和排序、按完整可执行文件路径匹配工作空间，以及 Win32 窗口枚举 / 激活适配器。
- `src/super_brain/window_service.py`：调用现有 TaskService / PermissionService 的逐次确认、一次性领取、重复请求抑制和任务审计。
- `src/super_brain/window_gui.py`：用户主动打开的中文窗口中心；筛选、刷新、工作空间匹配和非阻塞切换。
- `src/super_brain/app.py`：主页入口及关闭期间的异步收尾。
- `src/super_brain/skills.py`：登记 `desktop.window.switch`，权限声明为 `desktop.window.activate`，并加入精确命令 ID `desktop.window.switch` / `切换运行窗口`。
- `src/super_brain/permissions.py`、`storage.py`：统一执行关口校验窗口身份摘要；通过 SQLite `BEGIN IMMEDIATE` 原子限制同一窗口身份的活动请求，并为未开始取消与异常恢复留下状态记录。

## 技术选型

使用 Python 标准库 `ctypes` 调用 Win32 `EnumWindows`、`IsWindow*`、`GetWindowThreadProcessId`、`GetWindowTextW`、`GetClassNameW`、`ShowWindow(SW_RESTORE)`、`SetForegroundWindow`、`GetForegroundWindow`、`OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION)`、`QueryFullProcessImageNameW` 和 `GetProcessTimes`。只枚举可见顶层窗口，排除 owner/tool windows 与可检测到的 cloaked windows；进程信息无法读取时安全跳过。不会访问子控件、键盘、屏幕像素或进程内存。

目标身份由 HWND、PID、线程 ID、进程创建时间、规范化完整可执行文件路径和窗口类名共同组成。执行前重新检查该身份，避免把已复用的 HWND 当成原窗口。该身份只在内存内使用；本地任务目标列只记录最终 SHA-256 摘要，不记录标题、PID、HWND 或程序路径。

Windows 的前台窗口限制由系统决定。本程序只调用公开的恢复和前台请求接口；若 Windows 拒绝或未确认前台窗口，记录为失败 / 未确认，不模拟输入、不附加线程、不绕过焦点限制。PowerToys 不作为依赖；Snap Layouts 继续使用 Windows 原生界面。

## 技能、权限与记录

技能中心可查看、启停 `desktop.window.switch`。关闭技能会在 `issue_local_operation` / `claim_local_operation` 阶段拒绝新建或未开始的操作。执行动作必须从显式用户选择与确认发起；技能声明不是对任意窗口的永久授权。

创建的任务记录状态、一次性授权决定、固定操作类型、执行时间和结果类别。活动同一窗口目标使用不透明身份摘要去重；两个服务实例并发创建请求时由短 SQLite 写事务串行判定。退出面板时，尚未领取的请求通过现有执行线程异步取消；一旦统一权限关口提交领取，即视为已进入单次不可安全中断调用区间，安全收尾并写审计。进程在领取后意外退出则标记结果未知并要求人工检查，不自动重试。

同一 Python 进程中的模块不是安全沙箱。该功能没有进程终止、强制关闭窗口、管理员权限、联网、遥测或窗口常驻监听服务。

## 工作空间联动

复用 SB-003C 的工作空间应用清单。只对 `WorkspaceService` 返回的应用目标，以规范化完整程序路径匹配当前列表；不按名称、图标或窗口标题猜测。每个匹配窗口独立显示 PID、当前标题、最小化和可操作状态，供用户再次明确选择。目录项不映射为窗口。列表不完整时缺失结果标为“未知”；未发现不触发启动。

## 使用 / 演示步骤

1. 在 Windows 上以标准用户权限启动源码版应用，打开主页“运行窗口与快速切换”。面板打开时按需枚举窗口，点击“刷新窗口”可再次枚举。
2. 按应用名或当前窗口标题筛选；同一应用的窗口通过当前标题和 PID 区分。
3. 选择一个可操作窗口，核对确认框中的应用、标题、可执行文件路径和 PID，再确认本次切换。若窗口最小化，应用会请求恢复后再请求前台激活。
4. 查看面板状态及技能中心的“技能与任务”日志。成功仅在 Windows 前台句柄确认一致时记录；拒绝、过期身份、失败和未知状态会明确说明。
5. 在既有“工作空间、常用入口与剪贴板文本”中登记应用并加入工作空间，再打开窗口中心的“工作空间窗口”页，检查 exact-path 匹配并选择已存在窗口。不会自动启动缺失应用。
6. 若窗口标题或应用路径含敏感内容，注意它们会暂时显示在当前面板和系统确认框中；关闭窗口面板后界面对象会释放，不会形成标题历史。

## 项目依赖

- Python `>=3.10`。
- 运行依赖：无第三方依赖，仅 Python 标准库与 Windows 原生 API。
- 构建依赖：可选 PyInstaller `==6.16.0`，仅用于 Windows 候审构建；不属于运行依赖。
- 断网核心运行不调用任何网络服务。

源码运行：

```powershell
$env:PYTHONPATH = "$PWD\src"
py -3 -m super_brain
```

## 测试与状态

自动化全量结果见 `TEST-RESULTS-SB-005A.md` 和 `test-results/SB-005A-full-suite.txt`。非 Windows 环境使用模拟窗口列表与假后端验证逻辑，不能替代 Win32 行为验收。**Windows 11 实机测试未完成。**

源码 ZIP 和 SHA-256 在交付目录根部的 `SB-005A-source.zip` 与 `SB-005A-source.zip.sha256`。未生成 Windows 可执行程序，也未声明 Windows 打包验收。

## 已知限制与风险

- 本次执行环境为 Linux，实际 `EnumWindows` 枚举、DWM cloaked 过滤、受保护进程访问、HWND 生命周期、`ShowWindow`、`SetForegroundWindow` 的焦点策略以及真实 Tk 窗口交互都未在 Windows 11 实机验证。
- Windows 前台激活可能因焦点规则被拒绝；这是系统限制，用户需手工切换。
- 受保护进程或无法读取映像路径的窗口会被跳过；工作空间不完整匹配会显示“未知”。
- 窗口标题只在枚举对象和 GUI 的短期内存中存在；程序无法控制浏览器、系统或其他应用各自的窗口历史功能。
- 本功能只提供窗口切换，不恢复窗口布局、不调整大小 / 位置、不关闭窗口，也不声明“应用已准备好”。
- 任务数据库记录身份摘要用于重复保护；它不是窗口标题，但仍是本机审计元数据。
- 本批测试不能证明目标电脑性能达标、完全断网行为、Windows 可执行打包或真实硬件行为。

## 下一步建议

提交总控独立复验。本批完成即停止；未获得新施工令前不启动 SB-005B 或其他扩展。

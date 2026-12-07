# 交付物 I：缺陷等级、影响范围、五问总答与分阶段整改建议

## 一、直面审计令第十一节核心五问

### 1. 哪些功能已经真正完成（A 类核心可用 + 安全基座稳固）
- **独立持久化基础设施**：单会话锁、路径安全校验、损坏文件防覆盖保护、`DeferredDeviceShutdown` 异步收尾（除 P0 删初始空间边界外）。
- **私人闪记**（独立私密库按需创建 + CRUD + 全文搜索 + 保存/删除/清空确认）。
- **常用入口（收藏）**（5 类目标、原子持久化、失效检测、V1 收藏只读迁移）。
- **外观与快捷键设置**（浅色/深色、标准/紧凑、应用内快捷键编辑与安全恢复默认）。
- **全局应用内快捷命令搜索（Ctrl+K）**（43 入口 + 动态工作空间/应用/目录/工作流定位）。
- **通用技能目录**（V1 内置技能启停确认，含 `file.rename` 硬锁）。
- **只读历史与记录类能力**：工作空间任务历史、文件搜索任务历史、自动化活动与运行历史、设备人工观察与健康记录、V1→V2 离线 CLI 迁移工具。

### 2. 哪些功能需要接入整改（代码已基本具备，须修接入/路由/跨模块断点）
- **工作空间持久化恢复与多空间启动**：修复 **DEF-01（P0）** 删初始空间致重启崩溃、**DEF-02（P1）** 新建/复制空间启动按钮被 QML 硬锁。
- **私人资料本地文本索引**：修复 **DEF-03（P1）** 与文件工具 `filesystem.open_directory` 授权冲突。
- **全部工具目录与剪贴板/应用/技能状态**：修复 **DEF-04（P1）** `ClipboardReadBridge.enabled` 缺失、**DEF-05（P1）** `AppsPage` 4 张死卡片与 `#20/#21/#23` 误报、**DEF-13（P2）** `#22` 演示模式假阳性与设置页过期状态。
- **设备监测与关闭门**：修复 **DEF-06（P1）** 设备页采样间隔调用不存在方法、**DEF-07（P1）** `DeviceMonitorBridge.prepareClose` 缺 `@Slot`、**DEF-12（P2）** `scenarioInsight` 补入关窗门。
- **自动化 `plan` 页与工作流 `preview` 页及步骤摘要**：修复 **DEF-10 / DEF-12（P2）**，打通独立标签页与跨模块步骤摘要映射。
- **工作空间关联**：修复 **DEF-12（P2）** 过滤掉后端拒绝的 `route` 收藏。
- **CLI 启动参数**：修复 **DEF-11（P2）** `--dev-window-size` 静默退回 `demo` 模式陷阱。

### 3. 哪些功能需要补充开发（或提报总控裁决是否纳入本阶段）
- **应用页直接登记本机 `.exe`**（当前被迫跳工作空间页登记）与 `#23 任务与权限记录中心` 的清晰归位。
- **文件重命名预览（正式模式真实目录只读预览）**：待总控裁决是补充打通真实授权目录只读预览，还是正式模式收起预览功能。
- **文件整理（分类/归档/移动）**：当前全仓零实现，须总控裁决延期或立项开发（`FILE-CORE03` 重命名执行继续维持锁定）。
- **V2 独立桌面安装包 / 快捷方式分发** 与 **V1→V2 GUI 迁移向导**：当前仅有源码运行方式与离线 CLI 迁移脚本，须总控裁决本版交付边界。
- **工作流支持含授权目录的工作空间**、**工作空间关联一键直达/应用预设**、**文件修改时间与每周星期友好输入控件**。

### 4. 哪些功能仅需调整产品表达（业务已通，但工程术语/实验文案泄漏）
- 私人闪记、设备健康记录、本地自检与报告、设备历史趋势、个人技能卡、通用技能目录、自动化规则中心与活动/运行历史、工作流中心与编辑器、协调队列/洞察/情境规则、剪贴板说明、设置中心说明等全部正式页面中的 **271 处 QML/JS 命中与高优先 Python 状态文案**（完整对照见交付物 H），原则为「先修接入、后洗文案、严禁伪装实验模式」。

### 5. 哪些功能仍缺乏证据（G 尚未验证，须批复专项隔离验证方案后实测）
- 正式模式真实本机 `.exe` 登记 → 授权 → 工作空间/单应用启动 → 重启恢复全链路。
- 正式模式已登记应用真实 Windows 窗口枚举与前台激活（`REALUSE05` 历史 BLOCKED）。
- 正式模式定时自动化到点调度、设备事件触发与工作流跨模块审批运行。
- 正式模式文件搜索 + 定位 + 私人资料文本索引联动（待 DEF-03 修复后验证）。
- 正式模式 `DeviceCore04` 本地自检（核查 `v2-local-diagnostics-scope` 无 `config.ini` 时自检项表现）及 ZIP/HTML 导出。
- 历史未验证环境项：原生中文 IME、Windows 讲述人（BLOCKED）、100%/150% DPI、1920×1080 原生验收、人类真机滚轮、`EE01`。

## 二、缺陷分级与影响范围总表（14 项）

| 缺陷 ID | 严重等级 | 影响模块 | 源码位置 | 影响范围与现象 | 整改建议 |
| --- | --- | --- | --- | --- | --- |
| DEF-01 | **P0（阻断）** | 数据持久化 / 正式启动恢复 | `v2/app/workspace_core_bridge.py:700-728,1137-1160` | 用户在正式模式下删除初始默认工作空间后重启，因 `v2_product_profile_meta.workspace_id` 悬空永久抛出 `PersistentWorkspaceError`，导致整个产品档案无法启动。 | 禁止删除元数据锚定空间，或删除时在同事务中将 `v2_product_profile_meta.workspace_id` 迁移至剩余有效空间/允许空空间列表启动。 |
| DEF-02 | **P1（严重）** | 工作空间多空间启动 | `v2/app/qml/pages/WorkspaceCorePage.qml:1221-1226` | 新建或复制的任何第 2+ 个工作空间因按钮硬锁 `selectedId === userApplicationWorkspaceId`，永远无法点击「生成启动预览」。 | 正式/用户选择模式下改为仅依据 `root.executionLab.canPrepare && !workspaceCore.dirty && !workspaceCore.stale`（保留固定目标实验模式的单空间限制）。 |
| DEF-03 | **P1（严重）** | 文件工具 ↔ 私人资料索引跨模块冲突 | `v2/app/domain/personal_knowledge_lab.py:748-760` | 目录在文件工具中授予「打开所在文件夹」（`filesystem.open_directory`）后，私人资料本地文本索引立即报错阻断该目录。 | 在 `personal_knowledge_lab.py:755` 放行已审核的 `filesystem.open_directory` 共存（继续严格拒绝 `filesystem.rename` 及未知权限）。 |
| DEF-04 | **P1（严重）** | 全部工具目录状态误报（剪贴板） | `v2/app/clipboard_read_bridge.py:38-81`; `AllFeaturesPage.qml:44-46` | `ClipboardReadBridge` 缺少 `@Property(bool) enabled`（QML 实测 `undefined`），导致正式模式下 `#6 剪贴板文本` 永久误报「当前会话未连接」。 | 为 `ClipboardReadBridge` 补加基于真实服务状态的 `@Property(bool) enabled` 并同步 `AllFeaturesPage` 检查。 |
| DEF-05 | **P1（严重）** | 应用页双轨分裂、4 张死卡片与 3 处目录误报 | `v2/app/qml/pages/AllFeaturesPage.qml:76-77`; `AppsPage.qml:77,420-743` | 正式模式使用 `workspaceUserApplication` + `applicationDirectLaunch`，但总目录检查死桥 `appCatalog.enabled` 致 `#20/#21/#23` 误报未连接；`AppsPage` 仍渲染 4 张死合成卡片且缺 `.exe` 登记按钮；`#23 任务与权限记录中心` 路由错指向 `apps`。 | 1) `AllFeaturesPage` 按正式桥判定连接态；2) 正式模式隐藏 `AppsPage` 4 张合成卡片并补齐直接登记 `.exe` 入口；3) 将 `#23` 正确路由至统一任务历史（`coordination/task-history`）或在 `AppsPage` 接入脱敏任务与权限记录。 |
| DEF-06 | **P1（严重）** | 设备监测页采样间隔修改报错失效 | `v2/app/qml/pages/DeviceLivePanel.qml:128`; `shell_bridge.py` | 设备页下拉调用不存在的 `shell.setDeviceSampleInterval(...)`（实测 `undefined`），点击报错失效。 | 改为调用 `deviceMonitor.setSampleInterval(...)` 或在 `ShellBridge` 补齐转发槽函数。 |
| DEF-07 | **P1（严重）** | 设备监测关窗前 QML 拦截门失效 | `v2/app/device_monitor_bridge.py:449`; `App.qml:626-628` | `DeviceMonitorBridge.prepareClose()` 缺少 `@Slot(result=bool)`（实测 `undefined`），QML 关窗门跳过检查，退化为关窗后由 Python 异常恢复。 | 为 `DeviceMonitorBridge.prepareClose()` 补加 `@Slot(result=bool)` 装饰器并补自动化回归。 |
| DEF-08 | **P1（严重/待裁决）** | 文件重命名预览正式模式不可用 | `v2/app/domain/file_rename_preview.py:435-436`; `main.py:795-807` | 正式模式虽装配 `fileRenamePreview.enabled == True` 并可存规则 JSON，但拒绝所有 `isolated_root` 以外的真实目录，实质仅 `--dev-file-lab` 可用。 | 提报总控裁决：方案 A（开放对已授权搜索目录只读生成重命名预览、仍锁定 `FILE-CORE03` 执行）或方案 B（正式模式隐藏预览卡片、明确标示暂未开放）。 |
| DEF-09 | **P1（严重）** | 正式模式工程语言与「临时/隔离实验」误导文案泛滥 | 24 个 QML/JS 文件（271 处）+ 51 个 Python 模块（1090 处） | 正式模式出现「退出时清理本次隔离数据库」「隔离设备实验」「本机定时隔离实验」「请勿在验收时读取真实私人内容」「FILE-CORE03」「QML/HWND/PID」「页面已接入·操作按服务状态核验」。 | 按交付物 H 分模式清洗正式文案（先修接入再换状态词），同时保持真实 `--dev-*` 实验模式的显式实验标识不变。 |
| DEF-10 | **P2（中等）** | 自动化 `plan` 页与工作流 `preview` 页占位未接线 | `AutomationPage.qml:898-912`; `WorkflowCenterPage.qml:1140-1154` | 两个独立稳定入口（`#33`、`#35`）在正式模式仍硬编码「未接入/未开放」，与实际功能已可用矛盾。 | 分别绑定真实待确认工作空间计划列表与待处理工作流审批面板（或直达对应数据视图）。 |
| DEF-11 | **P2（中等）** | CLI 窗口参数陷阱（`--dev-window-size` 静默切回 demo） | `v2/app/main.py:59` | 仅传 `--dev-window-size` 会将 `product_mode` 判为 `False`，静默退回 `demo` 演示壳。 | 将纯窗口尺寸参数与实验模式标志解耦，并确保正式模式实机验收不误落入演示/隔离模式。 |
| DEF-12 | **P2（中等）** | 工作流列表步骤摘要误标、工作空间关联 `route` 必败、协调页缺关窗检查与 JSON 原样渲染 | `workflow_center_lab.py:668`; `workspace_associations.py:24,251`; `main.py:858`; `CoordinationPage.qml:1039` | 跨模块工作流摘要显示「不可编辑步骤」；下拉可选 `route` 收藏但保存必败；情境卡草稿切页后不被关窗门拦截；条件原样输出 `JSON.stringify`。 | 分别修正查表属性、过滤下拉选项、注册 `scenarioInsight.prepareClose` 至 `lifecycle.add_check`、格式化中文条件标签。 |
| DEF-13 | **P2（中等）** | 首页四次元口袋跳转错位、重复摘要卡片、设置页过期状态、`#22` 演示模式假阳性 | `HomePage.qml:427,491,575`; `SettingsPage.qml:562,826,913`; `AllFeaturesPage.qml:84-85` | 口袋「设备与协同」误跳 `all`；两张任务卡重复且冷启未刷新；设置页误报常用入口/诊断尚未接入；演示模式 `#22` 假阳性。 | 修正口袋目标路由、合并/区分首页运行与近期任务摘要、同步设置页真实状态、`#22` 增加 `skillCatalog.connected` 判断。 |
| DEF-14 | **P3（体验/待裁决）** | 文件时间/每周日期工程输入方式；工作流不支持目录型空间；V2 安装包与 GUI 迁移向导缺失 | `FilesPage.qml:278`; `automation_rule_lab.py:578`; `workflow_center_lab.py:178`; `packaging/`; `migrate_profile.py` | 普通用户门槛高，且尚无正式桌面安装包分发方案。 | 日期/星期改友好控件；其余由总控裁决是否纳入 V0.16 或排入下个批次。 |

## 三、分阶段整改建议路线图

- **阶段 1（P0/P1 正式模式阻断清零，建议设为 Batch 05 功能接入必过前置门禁）**：
  - 一次性修复 `DEF-01`（P0 删初始空间重启锁死）、`DEF-02`（P1 多空间启动门）、`DEF-03`（P1 定位权阻断文本索引）、`DEF-04`（P1 剪贴板 `enabled`）、`DEF-05`（P1 应用页死卡片与 3 入口误报）、`DEF-06`（P1 设备页改间隔）、`DEF-07`（P1 `deviceMonitor.prepareClose` `@Slot`），并取得总控对 `DEF-08`（真实目录重命名预览口径）的裁决。
- **阶段 2（P2 跨模块与页面完整度补齐）**：
  - 修复 `DEF-10`（自动化 `plan` / 工作流 `preview` 占位接线）、`DEF-11`（`--dev-window-size` 陷阱）、`DEF-12`（工作流摘要/关联 `route`/情境关窗门/条件中文渲染）、`DEF-13`（首页口袋与摘要/设置页状态/`#22` 假阳性）。
- **阶段 3（全产品表达去工程化，严格只洗正式模式、保留实验标识）**：
  - 按交付物 H 逐文件清理正式模式中的「隔离实验 / 临时数据库 / 合成目标 / V1 / SQLite / UNKNOWN / FILE-CORE03 / 验收时 / 页面已接入·操作按服务状态核验」，并确保全部 `--dev-*` 实验分支与 `--demo-shell` 保持显式实验标识。
- **阶段 4（经总控批准后的专项隔离实测 + 交付边界决策）**：
  - 在新批复的隔离环境运行下节 5 项专项验证方案；就 `MISS-01`（文件整理）、`MISS-02`（V2 安装包）、`MISS-03`（GUI 迁移向导）执行总控裁决。

## 四、拟提报总控另行审批的 5 项专项隔离验证方案（本轮未越权执行）

| 方案编号 | 验证目标 | 隔离环境与安全边界 | 核心验证点（均不触碰正式用户库） |
| --- | --- | --- | --- |
| PLAN-VAL-01 | 正式模式多工作空间 CRUD + 删除初始空间重启 + 安全测试 `.exe` 真实启动闭环 | 独立临时 `LOCALAPPDATA` + 仅限内置无害 `workspace_launch_smoke.exe` 副本 | 验证 DEF-01/DEF-02 修复后：新建第 2 空间、删除默认空间、重启恢复、单应用与多空间预览确认启动及进程退出核验 |
| PLAN-VAL-02 | 正式模式文件目录双授权 + 私人资料本地文本索引联动闭环 | 独立临时 `LOCALAPPDATA` + 临时测试目录（含 TXT/MD/CSV，与资料区不重叠） | 验证 DEF-03 修复后：同目录同时授予 `search` + `open_directory` 仍可建立文本索引、搜索片段、撤权清缓存且不改源文件 |
| PLAN-VAL-03 | 正式模式设备监测、采样间隔保存、本地自检与脱敏 ZIP/HTML 导出及关窗门 | 独立临时 `LOCALAPPDATA` + 临时输出目录 | 验证 DEF-06/DEF-07 修复后：设备页改间隔落盘并重启保留、采样中点击关闭被 QML 关窗门首层拦截、自检与 ZIP/HTML 独占新建校验 |
| PLAN-VAL-04 | 正式模式定时自动化、设备事件触发与跨模块工作流人工审批闭环 | 独立临时 `LOCALAPPDATA` + 显式临时测试规则（总控单批授权） | 验证重启自动撤权、手动/短周期定时触发、工作空间审批暂停与拒绝/批准路径、自动化联动恢复候选与 `UNKNOWN` 只读恢复 |
| PLAN-VAL-05 | 真实桌面窗口管理（`REALUSE05` 补验）+ 多 DPI/IME/讲述人专项验收 | 专用可交互 Windows 桌面会话（100%/125%/150% DPI + 无障碍权限 + 独立临时 `LOCALAPPDATA`） | 验证已登记无害测试窗的真实 HWND 归属、`SetForegroundWindow` 前台激活、中文 IME 组合键、1920×1080 全屏与 Narrator 可读性 |

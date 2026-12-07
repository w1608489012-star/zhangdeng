# 交付物 C：正式运行模式服务接入矩阵与状态生成条件专项报告

## 一、正式启动装配机制与 5 种启动模式实测对比

在未修改源码的 `v2/app/main.py` 中，`apply_startup_profile()`（`main.py:56-83`）决定运行模式：
- **无任何 `--dev-*` 参数且无 `--demo-shell`**：进入正式产品模式（`product_mode = True`, `sessionMode = 'product'`），持久化数据目录锁定为 `%LOCALAPPDATA%\ZhangdengV2\profile`，自动启用 13 项内部业务能力开关（`dev_isolated_db`, `dev_workspace_user_app_lab`, `dev_app_workspace_persistent`, `dev_device_lab`, `dev_knowledge_lab`, `dev_personal_skill_lab`, `dev_automation_lab`, `dev_automation_manual_run`, `dev_automation_schedule`, `dev_automation_workflow_link`, `dev_workflow_lab`, `dev_workflow_manual_run`, `dev_window_management`），主动关闭 8 项纯合成/单次实验开关（`dev_plan_lab`, `dev_workspace_execution_lab`, `dev_file_lab`, `dev_app_lab`, `dev_app_execution_lab`, `dev_window_lab`, `dev_skill_lab`, `dev_automation_once_schedule`）。
- **关键 CLI 陷阱（已实测证实）**：`main.py:59` 将 `options.dev_window_size is not None` 计入 `requested_development`，导致**仅传 `--dev-window-size 1366x800` 会静默退化为 `sessionMode = 'demo'`**；而 `FULL-NATIVE01` 使用的 `--dev-isolated-db --dev-window-size ...` 实际进入 `sessionMode = 'isolated_workspace'`，主动关闭了 20 余项业务桥接。这也是原生验收截图中大量工具页显示「当前会话未连接」的直接原因之一。

| 实测探针场景 | CLI 启动参数 | sessionMode | 退出码 | 当前会话可用 | 页面已接入·操作按服务状态核验 | 当前会话未连接 | 宿主机真实资料零改动 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 正式模式冷启 (`product_mode_cold`) | （无参数） | `product` | 0 | 3 | 36 | **4（全为接入/判断缺陷）** | True |
| 正式模式重启 (`product_mode_reopen`) | （无参数，同临时档案） | `product` | 0 | 3 | 36 | **4（全为接入/判断缺陷）** | True |
| 隔离工作空间 (`isolated_db_mode`, `FULL-NATIVE01` 基线) | `--dev-isolated-db --dev-window-size 1366x800` | `isolated_workspace` | 0 | 3 | 6 | 34（隔离模式主动未接入） | True |
| 演示壳 (`demo_shell_mode`) | `--demo-shell` | `demo` | 0 | 2 | 6（含 #22 假阳性） | 35 | True |
| 窗口参数陷阱 (`window_size_only_trap`) | `--dev-window-size 1366x800` | `demo` | 0 | 2 | 6（含 #22 假阳性） | 35 | True |

## 二、「页面已接入 · 操作按服务状态核验」与「当前会话未连接」实际生成条件解剖

源码位置：`v2/app/qml/pages/AllFeaturesPage.qml:37-117` 与 `v2/app/qml/pages/FeatureCatalog.js:1-95`。
```javascript
function statusFor(feature) {
    if (!feature.route && !feature.settingsCategory) return "尚未接入"
    if (feature.capability && !capabilityEnabled(feature.capability)) return "当前会话未连接"
    return feature.partial ? "页面已接入 · 操作按服务状态核验" : "当前会话可用"
}
```

### 1.「页面已接入 · 操作按服务状态核验」的真实成因
- `FeatureCatalog.js` 中 43 项稳定入口有 **40 项静态硬编码 `partial: true`**（仅 `home`、`navigation`、`quick-commands` 为 `partial: false`）。
- 因此，只要服务已连接，这 40 项入口**在任何模式下都不可能显示「当前会话可用」**，在正式模式中全部（除 4 项误报未连接外共 **36 项**）永久输出这段工程式状态字符串。
- 更严重的是，这段统一文案把**真正正式可用**（如私人闪记、常用入口、工作空间历史）、**有条件可用**（如文件搜索、设备监测）、**仅实验可用**（`#10 file-rename-preview` 在正式模式无法对真实目录生成预览）和**页面占位未接线**（`#33 automation-workspace-plan`、`#35 workflow-approval-preview`）全部混为同一句话，掩盖了真实的业务就绪度差异。**严禁仅删除该文字，必须先修复真实接入与能力分层，再改为诚实、清晰的产品状态表达。**

### 2.「当前会话未连接」的 4 类本质原因精确区分
| 归因类别 | 出现场景 | 涉及入口/服务 | 精确根因与处置要求 |
| --- | --- | --- | --- |
| ① 正式模式接入/属性缺陷（BUG） | 正式模式（无参数）下永久出现 | `#6 workspace-clipboard-text`、`#20 skills-apps-tasks`、`#21 skills-apps-tasks-apps`、`#23 skills-apps-tasks-tasks` | BUG-01：`ClipboardReadBridge` 未声明 `@Property(bool) enabled`（QML 实测 `typeof === 'undefined'`）；BUG-02：`AllFeaturesPage.qml:76-77` 仅检查已废弃实验桥 `appCatalog.enabled` 而忽略正式桥 `workspaceUserApplication.enabled` / `applicationDirectLaunch.enabled` / `scenarioInsight.enabled`。**必须修代码，不可靠改文案掩盖。** |
| ② 隔离/演示模式主动未接入（设计行为） | `--dev-isolated-db`（如 `FULL-NATIVE01`）或 `--demo-shell` | 隔离模式 34 项 / 演示模式 35 项 | 按 `main.py` 隔离边界主动置 `adapter=None`，保护测试不触碰无关子系统。属于预期行为，但提示应明确指出当前为「隔离测试/演示模式」，而非与正式故障混淆。 |
| ③ 用户尚未授权或未启动（正常前置条件） | 正式模式页面内部操作按钮禁用 | 文件搜索（未登记目录/未授搜索权）、应用启动（未登记 `.exe`/未授权）、设备监测（未点开始监测）、自动化调度（重启后授权自动撤销） | 服务本身已连接，按钮禁用是因为安全底线要求用户显式登记/授权/启动；应明确提示下一步操作而非报「未连接」。 |
| ④ 反向假阳性（演示模式误报已接入） | `--demo-shell` 与 `--dev-window-size` 陷阱模式 | `#22 skills-apps-tasks-skills`（通用技能目录） | `AllFeaturesPage.qml:84-85` 仅判断 `skillCatalog !== null`，漏判 `skillCatalog.connected`（实测 `False`），导致无后端时仍报「页面已接入」。 |

## 三、全部 27 个 QML 上下文服务逐项 8 问接入矩阵（正式模式）

| 上下文对象 | Bridge 类 | 1.真实实现 | 2.正式注册 | 3.Bridge-Service连接 | 4.依赖开发参数 | 5.依赖实验夹具 | 6.默认关/锁 | 7.正式可用 | 8.未连接/异常真实原因 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| preferences | SettingsPreferenceService | 是 | 是 | 是 | 否 | 否（读写 `%LOCALAPPDATA%\ZhangdengV2\profile\preferences.json`） | 否 | 是 | 已连接（无未连接原因） |
| shell | ShellBridge | 是 | 是 | 部分（缺 `setDeviceSampleInterval`；`status` 初始文案仍为合成态） | 否 | 否（演示态保留内存样例，但 `product_mode` 不使用） | 否 | 部分（路由可用；设备间隔转发缺失导致 BUG-03） | 缺陷：未转发 `setDeviceSampleInterval`（DeviceLivePanel.qml:128）且 `status` 未按正式模式覆盖 |
| workspaceCore | WorkspaceCoreBridge | 是 | 是 | 是（`enabled=True`, `persistentWorkspaceMode=True`） | 否 | 否（持久化 `workspace.sqlite3`，但删初始空间触发 P0 锁死） | 否 | 有条件（正常可用；删除初始默认空间后重启失败） | P0 缺陷：`v2_product_profile_meta.workspace_id` 未随删除迁移 |
| commandNav | CommandNavigationBridge | 是 | 是 | 是（`enabled=True`） | 否 | 否（读 V1 `QuickCommandService` + `FeatureCatalog.js`） | 否 | 是 | 已连接 |
| planPreview | PlanPreviewBridge | 是 | 是 | 是（`enabled=True`, `canGenerate=True`） | 否 | 否（写 `workspace.sqlite3`；状态文案仍称「隔离 SQLite」） | 否 | 有条件（须所选空间含目标） | 已连接；页面未选中带目标空间时按钮禁用属正常业务条件 |
| workspaceExecution | WorkspaceExecutionBridge | 是 | 是 | 是（`enabled=True`, `state=idle`） | 否 | 否（`fixture_override` 为用户选定持久化标识，非合成程序） | 部分（QML 按钮硬锁仅首空间可点） | 部分（仅初始空间可点启动预览；新建/复制空间被 QML 锁死） | P1 缺陷：`WorkspaceCorePage.qml:1223-1224` 误锁 `selectedId === userApplicationWorkspaceId` |
| workspaceUserApplication | UserApplicationWorkspaceBridge | 是 | 是 | 是（`enabled=True`） | 否 | 否（读写 `v2_selected_app_targets` + V1 `application_targets`） | 否 | 有条件（仅工作空间页可登记，应用页仅可授权/撤权） | 已连接；但 `AllFeaturesPage` 误检 `appCatalog.enabled` 致应用目录误报未连接 |
| applicationDirectLaunch | ApplicationDirectLaunchBridge | 是 | 是 | 是（`enabled=True`, `state=idle`） | 否 | 否（经 V1 `TaskService` + `WindowsApplicationLauncher`） | 否 | 有条件（须先登记并授权应用） | 已连接；但 `AppsPage` 混排 4 张死实验卡片干扰主流程 |
| workspaceHistory | WorkspaceHistoryBridge | 是 | 是 | 是（`enabled=True`） | 否 | 否（读 `workspace.sqlite3`） | 否 | 是 | 已连接 |
| fileSearch | FileSearchBridge | 是 | 是 | 是（`enabled=True`, `persistentMode=True`） | 否 | 否（共享 `PersistentFileDirectoryRegistry` 与 V1 权限表） | 否 | 有条件（须先登记目录并授权） | 已连接；无目录时按钮禁用属用户尚未授权 |
| fileRenamePreview | FileRenamePreviewBridge | 部分（规则可保存；真实目录预览被阻断） | 是（`enabled=True`） | 是（Bridge 已连，但域适配器拒绝一切真实目录） | 生成预览依赖 `--dev-file-lab` | 生成预览强依赖 `isolated_root` 内合成目录及 `filesystem.rename` | 真实目录预览永久拒绝；真实执行 `FILE-CORE03` 永久锁定 | 否（正式模式仅能存规则 JSON，无法生成任何真实文件重命名预览） | 正式模式未打通：`file_rename_preview.py:435` 拒绝 `isolated_root` 外路径，且 `PersistentFileDirectoryRegistry` 永不授 `filesystem.rename` |
| fileTaskHistory | FileTaskHistoryBridge | 是 | 是 | 是（`enabled=True`） | 否 | 否（读 `workspace.sqlite3`） | 否 | 是 | 已连接 |
| deviceCore04 | DeviceCore04Bridge | 是 | 是 | 是（`enabled=True`, `state=idle`） | 否 | 否（检查正式 `workspace.sqlite3`，文案误称「隔离设备实验」） | 否 | 有条件（需用户手动点击运行/导出） | 已连接（文案残留隔离实验字样） |
| deviceMonitor | DeviceMonitorBridge | 是 | 是 | 部分（`enabled=True`，但 `prepareClose` 缺 `@Slot`） | 否 | 否（写正式 `workspace.sqlite3` 与 `device-monitor-preferences.json`） | 默认关闭采样（合规）；`prepareClose` QML 不可见（缺陷） | 有条件（需手动点击开始监测；QML 关窗门失效、设备页改间隔失效） | 已连接；BUG-03 致设备页改间隔失效，BUG-04 致 QML 关窗门跳过监测检查 |
| appCatalog | ApplicationCatalogBridge | 仅实验合成实现 | 否（`adapter=None`, `enabled=False`） | 否（正式模式主动不连） | 是（`--dev-isolated-db --dev-app-lab`） | 是（强依赖合成伪 `.exe` 夹具） | 正式模式默认关闭（按设计由 `workspaceUserApplication` 替代） | 否（仅实验模式） | 隔离实验主动未接入；但 `AllFeaturesPage` 与 `AppsPage` 仍绑定此死桥造成 BUG-02 |
| appLaunchPreview | ApplicationLaunchPreviewBridge | 仅实验演练实现 | 否（`adapter=None`, `enabled=False`） | 否 | 是（`--dev-app-lab`） | 是（合成目标演练） | 正式模式默认关闭 | 否（仅实验模式） | 隔离实验主动未接入；但 `AppsPage` 仍渲染其死卡片 |
| appExecution | ApplicationExecutionLabBridge | 仅实验替身实现 | 否（`adapter=None`, `enabled=False`） | 否 | 是（`--dev-app-execution-lab`） | 是（进程内测试替身） | 正式模式默认关闭 | 否（仅实验模式） | 隔离实验主动未接入 |
| windowSwitchLab | WindowSwitchLabBridge | 是（`RegisteredApplicationWindowBackend`） | 是 | 是（`enabled=True`, `liveMode=True`） | 否（正式模式设 `dev_window_management=True`） | 否（正式模式调用真实 Win32 `EnumWindows`/进程快照，仅过滤已登记应用） | 否 | 尚未验证（代码已接入，真实桌面 HWND 激活 `REALUSE05` 曾 BLOCKED） | 已连接；需先登记应用并手动点击刷新，实机激活待专项验证 |
| personalKnowledge | PersonalKnowledgeBridge | 是 | 是 | 是（`enabled=True`, `state=not_initialized`） | 否 | 否（独立私密库 `personal-knowledge.sqlite3` + 文件工具已登记目录） | 否 | 部分（闪记可用；若目录已授定位权则正文索引被 BUG-05 阻断） | 跨模块缺陷：`personal_knowledge_lab.py:755` 拒绝含 `filesystem.open_directory` 授权的目录 |
| clipboardReader | ClipboardReadBridge | 是 | 是 | 部分（服务已连 `tasks`，但 Bridge 缺少 `enabled` 属性） | 否 | 否（调用 V1 `WindowsClipboard` 与 `TaskService`） | 否 | 有条件（页面内按钮可用；全部工具页误报未连接） | P1 缺陷：`ClipboardReadBridge` 无 `@Property enabled`，导致 `AllFeaturesPage.qml:46` 求值 `undefined` 误报未连接 |
| skillCatalog | SkillCatalogBridge | 是 | 是 | 是（`connected=True`） | 否 | 否（读 V1 `router.registry` 与 `skills` 表） | 否（仅 `file.rename` 锁定） | 是 | 已连接；另在 `--demo-shell` 下 `AllFeaturesPage.qml:84-85` 未判 `connected` 造成假阳性 |
| personalSkills | PersonalSkillBridge | 是 | 是 | 是（`enabled=True`, `persistentWorkspaceBinding=True`） | 否 | 否（保存于 `app-data/personal-skills/*.json`，绑定正式库） | 否 | 有条件（须先建有效工作空间） | 已连接 |
| favoritesStore | FavoritesBridge | 是 | 是 | 是（读写 `favorites.json`） | 否 | 否 | 否 | 是 | 已连接；但 `SettingsPage.qml:559-564` 误报「尚未接入」 |
| workspaceAssociations | WorkspaceAssociationBridge | 是 | 是 | 是（`enabled=True`） | 否 | 否（读写 `v2_workspace_associations` 表） | 否 | 部分（可读写存储；误暴露 `route` 收藏致保存必败，且无直达动作） | P2 缺陷：下拉过滤缺失 `route` 过滤 |
| automationRules | AutomationRuleBridge | 是 | 是 | 是（`enabled=True`, 4 项扩展许可全开，并已绑定 `workflowCenter` 与 `deviceMonitor`） | 否 | 否（复用正式 `workspace.sqlite3`） | 重启后自动关闭总开关与单规则授权（安全设计）；`plan` 页占位 | 有条件（须重新确认总开关与规则；仅应用运行期内调度） | 已连接；`AutomationPage` 的 `plan` 标签未接线 |
| workflowCenter | WorkflowCenterBridge | 是 | 是 | 是（`enabled=True`, `manualRunEnabled=True`, `crossModuleEnabled=True`，已绑定 `workspaceExecution`） | 否 | 否（复用正式 `workspace.sqlite3`） | 新工作流默认停用未授权（安全设计）；`preview` 页占位 | 有条件（须启用授权；含工作空间步骤仅支持纯应用空间且须人工审批） | 已连接；`WorkflowCenterPage` 的 `preview` 标签未接线，列表步骤摘要有漏映射 |
| scenarioInsight | ScenarioInsightBridge | 是 | 是 | 是（`enabled=True`，已绑定 `automationRules`/`workflowCenter`/`deviceMonitor` 事件源） | 否 | 否（复用正式 `workspace.sqlite3` + `scenario-insight/`） | 否（仅缺关闭前脏草稿拦截） | 有条件（须手动刷新；缺关窗拦截器注册） | 已连接；未加入 `main.py:858-875` 的 `lifecycle.add_check` |

## 四、正式模式实测核心绑定探针原始结论（零报错）

- `clipboardReader.enabled` -> QML `typeof` = **`undefined`**（BUG-01 实证）
- `deviceMonitor.prepareClose` -> QML `typeof` = **`undefined`**（BUG-04 实证）
- `shell.setDeviceSampleInterval` -> QML `typeof` = **`undefined`**（BUG-03 实证，实际方法在 `deviceMonitor.setSampleInterval` = `function`）
- `appCatalog.enabled` = **`False`**，同期 `workspaceUserApplication.enabled` = **`True`**、`applicationDirectLaunch.enabled` = **`True`**（BUG-02 实证）
- `AppsPage` 4 张合成实验卡片（`appCatalogDetailsCard`, `appLaunchPreviewCard`, `appCatalogHistoryCard`, `appLaunchHistoryCard`）在正式模式下 **`visible == True`**（BUG-02 页面残留实证）
- 正式模式冷启在临时 `%LOCALAPPDATA%\ZhangdengV2\profile` 真实建立 `workspace.sqlite3`（634,880 B）、`session.lock`（1 B）、`scenario-insight/config.ini`（147 B）、`app-data/knowledge/`（未提前建私密库）与 `app-data/personal-skills/`，并经关闭与重启二次打开均以 `rc=0` 正常恢复。

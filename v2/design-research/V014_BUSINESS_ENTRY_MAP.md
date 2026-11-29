# V0.14 设计入口与真实业务映射

以 `FeatureCatalog.js` 的43个稳定 UI ID 为唯一目录来源。页面/弹窗归属与服务名从当前 V2 `main.py` 装配、Bridge 和 Batch 02 最终报告核对。`partial` 是目录自述，不代表测试通过；运行状态必须继续由真实服务、会话能力及权限回读。

| # | 稳定 UI ID | 目录名称 | 路由 / 表面 | 真实服务与状态合同 |
|---:|---|---|---|---|
| 1 | `home` | 本机工作台 | `home` → HomePage.qml | **目录未标 partial；仍动态核验**。Home / DeviceCore04Bridge / ScenarioInsightBridge。本机会话状态摘要；不启动监控、不推断缺失事实。 |
| 2 | `navigation` | 导航与功能目录 | `all` → AllFeaturesPage.qml + FeatureCatalog.js | **目录未标 partial；仍动态核验**。ShellBridge.requestNavigate / App.qml 路由。43 项入口目录；目录可达不代表业务已完成。 |
| 3 | `quick-commands` | 快捷命令 | `commands` → App.qml 命令面板 | **目录未标 partial；仍动态核验**。QuickCommandService / CommandNavigationBridge / NavigationService。搜索与定位；不隐式启动应用、打开文件或执行工作流。 |
| 4 | `quick-control` | 快捷控制 | `quick-control` → QuickControlPage.qml | **目录标记部分/受限**。ScenarioInsightBridge / SettingsPreferenceService。暂停建议和免打扰作用于应用内协调偏好，不暂停底层任务。 |
| 5 | `workspace-clipboard` | 工作空间与剪贴板 | `workspace` → WorkspaceCorePage.qml | **目录标记部分/受限**。WorkspaceAssociationBridge / WorkspaceService / FavoritesStore / ClipboardReadBridge。可持久关联收藏、剪贴板安全转换预设、快捷入口；关联本身不授权。 |
| 6 | `workspace-clipboard-text` | 剪贴板文本 | `clipboard` → ClipboardPage.qml | **目录标记部分/受限**。ClipboardReadBridge / V1 TaskService / PermissionService。用户显式读取；快照核验、预览、复制或清空均按各自确认合同。 |
| 7 | `workspace-favorite-add` | 添加常用入口 | `favorites` → FavoritesPage.qml 添加入口对话框 | **目录标记部分/受限**。FavoritesBridge / FavoritesStore。稳定对象身份入藏；收藏不复制权限。 |
| 8 | `workspace-favorites` | 常用入口 | `favorites` → FavoritesPage.qml | **目录标记部分/受限**。FavoritesBridge / FavoritesStore / NavigationService。持久化排序、对象有效性回核、失效清理和来源上下文返回。 |
| 9 | `workspace-launch-preview` | 工作空间启动前计划 | `workspace` → WorkspaceCorePage.qml 计划预览 | **目录标记部分/受限**。PlanPreviewBridge / WorkspaceExecutionBridge / WorkspaceService / PermissionService。逐目标身份和权限检查；取消只阻止尚未开始的入口。 |
| 10 | `file-rename-preview` | 重命名预览 | `files` → FilesPage.qml 预览对话框 | **目录标记部分/受限**。FileRenamePreviewBridge / V1 FileOperationService。预览规则可保存；真实重命名保持 FILE-CORE03 LOCKED。 |
| 11 | `file-task-details` | 文件任务详情 | `files` → FilesPage.qml 任务详情 | **目录标记部分/受限**。FileTaskHistoryBridge / TaskService。只读真实任务事实；未知不显示为空或成功。 |
| 12 | `files` | 文件工具 | `files` → FilesPage.qml | **目录标记部分/受限**。FileSearchBridge / FileSearchAdapter / PersistentFileDirectoryRegistry / TaskService。名称、类型、大小、时间筛选；来源目录身份和权限复核。 |
| 13 | `device-profile` | 设备档案 | `device` → DevicePage.qml / DeviceLivePanel.qml | **目录标记部分/受限**。DeviceMonitorBridge / DeviceCore04Bridge / V1 sampling。按可用指标显示来源与时间；不可用不补造数据。 |
| 14 | `device-trends` | 设备历史趋势 | `device` → DeviceTrendsPanel.qml | **目录标记部分/受限**。DeviceHistoryBridge / V1 trend analysis。只基于持久采样；缺测和采样空档保持显式。 |
| 15 | `diagnostics` | 本地自检与报告 | `device` → DeviceSelfCheckPanel.qml | **目录标记部分/受限**。DeviceCore04Bridge / V1 read-only diagnostics。本地只读诊断与报告；不修复系统、不上传。 |
| 16 | `health-question-confirmation` | 健康问题确认 | `device` → DeviceHealthPanel.qml 确认对话框 | **目录标记部分/受限**。DeviceCore04Bridge / health record service。用户确认只记录确认，不等同于故障确诊或已修复。 |
| 17 | `health-records` | 健康记录 | `device` → DeviceHealthPanel.qml | **目录标记部分/受限**。DeviceCore04Bridge / health record service。观察、处理和解决分别记录；用户输入不覆盖设备事实。 |
| 18 | `running-windows` | 运行窗口 | `running-windows` → WindowSwitchPage.qml | **目录标记部分/受限**。WindowSwitchLabBridge / V1 WindowsWindowBackend。主动刷新与选择；按 HWND、PID、创建身份和已登记应用核验。 |
| 19 | `running-windows-workspaces` | 工作空间运行视图 | `running-windows` → WorkspaceCorePage.qml / WindowSwitchPage.qml | **目录标记部分/受限**。WorkspaceExecutionBridge / WindowSwitchLabBridge。工作空间目标与实际窗口独立匹配；发现不代表获准切换。 |
| 20 | `skills-apps-tasks` | 技能、应用与任务中心 | `apps` → AppsPage.qml 多标签 | **目录标记部分/受限**。ApplicationCatalogBridge / SkillCatalogBridge / ApplicationExecutionLabBridge / TaskService。应用登记、技能资格、任务事实分层显示。 |
| 21 | `skills-apps-tasks-apps` | 应用登记 | `apps` → AppsPage.qml 应用标签 | **目录标记部分/受限**。ApplicationCatalogBridge / UserApplicationWorkspaceBridge / ApplicationDirectLaunchBridge。应用登记和执行许可分离；启动仍须单次身份核验与授权。 |
| 22 | `skills-apps-tasks-skills` | 通用技能目录 | `skills-catalog` → SkillsCatalogPage.qml | **目录标记部分/受限**。SkillCatalogBridge / V1 SkillRegistry / unified skill call route。内置与个人技能来源、启停和执行资格分别展示。 |
| 23 | `skills-apps-tasks-tasks` | 任务与权限记录中心 | `apps` → AppsPage.qml 任务/历史标签 | **目录标记部分/受限**。ApplicationExecutionLabBridge / TaskService / permission audit。只读任务、事件与授权事实；未知不得重试。 |
| 24 | `personal-knowledge` | 私人闪记与资料库 | `personal-knowledge` → PersonalKnowledgePage.qml | **目录标记部分/受限**。PersonalKnowledgeBridge / PersonalKnowledgeLabAdapter / V1 PersonalKnowledgeService。本地闪记和私人索引使用既有独立私人库。 |
| 25 | `personal-knowledge-index` | 本地文本索引 | `personal-knowledge` → PersonalKnowledgePage.qml 资料索引标签 | **目录标记部分/受限**。PersonalKnowledgeService / PersistentFileDirectoryRegistry。目录搜索权和正文读取权双层授权；缓存清理与权限回读分开。 |
| 26 | `personal-skill-editor` | 个人技能卡编辑器 | `personal-skills` → PersonalSkillsPage.qml 编辑器 | **目录标记部分/受限**。PersonalSkillBridge / PersonalSkillTemplateService / WorkflowService.validate_definition。合法 2–8 步模板编辑；生成工作流默认停用、未授权。 |
| 27 | `personal-skill-invocation-preview` | 个人技能调用预览 | `personal-skills` → PersonalSkillsPage.qml 预览确认 | **目录标记部分/受限**。PersonalSkillBridge / prepare_invocation / materialize / WorkspaceExecutionBridge。一次性预览绑定对象身份和版本；依赖目标仍走独立业务门禁。 |
| 28 | `personal-skills` | 个人技能卡 | `personal-skills` → PersonalSkillsPage.qml | **目录标记部分/受限**。PersonalSkillTemplateService / PersonalSkillTemplateStore。技能配置跨会话恢复；启用不等于执行授权。 |
| 29 | `automation-rule-editor` | 自动化规则编辑器 | `automation` → AutomationPage.qml 编辑器 | **目录标记部分/受限**。AutomationRuleBridge / PersistentScheduleAutomationService / AutomationRuleService。V1 定义校验和版本控制；动作来源逐条限制。 |
| 30 | `automation-rules` | 自动化规则中心 | `automation` → AutomationPage.qml 规则列表 | **目录标记部分/受限**。AutomationRuleService / CoordinationService / WorkerFileLock。手动、已支持日程及设备事件受授权和准入约束；不运行任意脚本。 |
| 31 | `automation-rules-activity` | 自动化活动记录 | `automation` → AutomationPage.qml 活动标签 | **目录标记部分/受限**。AutomationRuleService.activities / run_events。通知动作是应用内持久活动，不是 Windows 系统通知。 |
| 32 | `automation-rules-runs` | 自动化运行记录 | `automation` → AutomationPage.qml 运行历史标签 | **目录标记部分/受限**。AutomationRuleService.list_runs / run_events。等待、运行、失败、跳过、取消、UNKNOWN 保持独立。 |
| 33 | `automation-workspace-plan` | 规则触发的工作空间计划 | `automation` → AutomationPage.qml 工作空间计划对话框 | **目录标记部分/受限**。start_from_automation / WorkspaceExecutionBridge。自动化来源不能替代人工审批或目标执行授权。 |
| 34 | `workflow` | 工作流中心 | `workflow-center` → WorkflowCenterPage.qml | **目录标记部分/受限**。WorkflowCenterBridge / WorkflowCenterLabAdapter / V1 WorkflowService / WorkflowRunner。保存、授权、审批和运行分开；自动化来源保持来源门禁。 |
| 35 | `workflow-approval-preview` | 工作流审批预览 | `workflow-center` → WorkflowCenterPage.qml 审批预览 | **目录标记部分/受限**。WorkflowService / CoordinationService / workflow approval bridge。审批只作用于绑定版本与步骤；拒绝、等待、取消不冒称完成。 |
| 36 | `workflow-editor` | 工作流编辑器 | `workflow-center` → WorkflowCenterPage.qml 编辑器 | **目录标记部分/受限**。WorkflowService.validate_definition / update_workflow。合法步骤按序和版本管理；不开放文件写入或任意脚本。 |
| 37 | `coordination` | 任务协调 | `coordination` → CoordinationPage.qml | **目录标记部分/受限**。ScenarioInsightBridge / ProactiveCoordinationService / CoordinationService。事项来源、优先级、时效、处理状态取自持久事实。 |
| 38 | `insights` | 只读洞察 | `coordination` → CoordinationPage.qml 洞察面板 | **目录标记部分/受限**。LocalInsightService。摘要来源可追溯；事实、推断、建议、未知分开。 |
| 39 | `proactive-coordination` | 主动协调 | `coordination` → CoordinationPage.qml 主动协调面板 | **目录标记部分/受限**。ProactiveCoordinationService / event callbacks。事件节流至少 5 秒；无高频轮询；忽略不等于解决。 |
| 40 | `scenario-editor` | 情境规则编辑器 | `coordination` → CoordinationPage.qml 情境编辑器 | **目录标记部分/受限**。ScenarioInsightBridge / ScenarioService / CoordinationPreferenceStore。多条件草稿与脏状态受离页、关闭守卫保护。 |
| 41 | `scenarios` | 情境建议目录 | `coordination` → CoordinationPage.qml 情境目录 | **目录标记部分/受限**。ScenarioAdviceService / ScenarioService / LocalInsightService。本地证据缺失或过期时给出未知/不可用，不推定正常。 |
| 42 | `settings` | 设置与状态 | `settings` → SettingsPage.qml | **目录标记部分/受限**。SettingsPreferenceService / PreferenceStore。偏好按 V2 数据边界持久化；恢复外观默认不删业务数据。 |
| 43 | `settings-shortcut-editor` | 快捷键编辑 | `settings` → SettingsPage.qml 快捷键分类 | **目录标记部分/受限**。SettingsPreferenceService / App.qml Shortcut。仅掌灯应用内快捷键；冲突校验，不注册系统全局热键。 |

## 施工解释

- 不新增 UI ID，不删除或改写产品 `FeatureCatalog.js`。原型仅从该目录生成目录名、类别、路由、能力声明和状态说明，并对过期描述套用 V0.14 设计侧覆盖文案。
- V0.14 原型是离线体验样机，不连接真实服务；其空态、状态和值均为合成展示。只有表中 V2 Bridge/V1 服务负责真实业务事实。
- 文件重命名执行继续 `FILE-CORE03 LOCKED`；系统通知、后台自动调度及 GUI 可见验收状态不因原型出现而改变。
- 最新 REM 状态以 `/v2/construction/FINAL_BATCH02_REPORT.md` 的最终补充表为准。早期历史章节保留为历史记录，不用于当前映射结论。

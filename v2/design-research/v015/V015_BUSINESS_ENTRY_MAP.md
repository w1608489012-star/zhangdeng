# V0.15 业务入口映射

来源：当前 `FeatureCatalog.js` 稳定 ID 与 V0.14 已核对的 Bridge/V1 服务合同。此表重排发现路径，不改变任何真实功能状态、权限或后端服务。正式页面合计仍为26；弹窗、页签和对象详情按所属页面复用。

导航根：工作台、工作空间、文件、自动化、资料与技能、全部工具；设置独立直达；Ctrl+K 是全局定位入口。若目录或服务不可用，沿用 V0.14 真实能力说明，不以静态原型表示已接通。

| UI ID | 稳定 ID | 功能 | V0.15 可发现入口 / 表面 | 继承的服务与状态合同 |
|---:|---|---|---|---|
| 1 | `home` | 本机工作台 | 工作台 → 本机工作台 | **目录未标 partial；仍动态核验**。Home / DeviceCore04Bridge / ScenarioInsightBridge。本机会话状态摘要；不启动监控、不推断缺失事实。 |
| 2 | `navigation` | 导航与功能目录 | 全部工具 → 目录与分类浏览 | **目录未标 partial；仍动态核验**。ShellBridge.requestNavigate / App.qml 路由。43 项入口目录；目录可达不代表业务已完成。 |
| 3 | `quick-commands` | 快捷命令 | 全局入口 → Ctrl+K 全局命令面板 | **目录未标 partial；仍动态核验**。QuickCommandService / CommandNavigationBridge / NavigationService。搜索与定位；不隐式启动应用、打开文件或执行工作流。 |
| 4 | `quick-control` | 快捷控制 | 全部工具 → 快捷控制 | **目录标记部分/受限**。ScenarioInsightBridge / SettingsPreferenceService。暂停建议和免打扰作用于应用内协调偏好，不暂停底层任务。 |
| 5 | `workspace-clipboard` | 工作空间与剪贴板 | 工作空间 → 空间列表与对象详情 | **目录标记部分/受限**。WorkspaceAssociationBridge / WorkspaceService / FavoritesStore / ClipboardReadBridge。可持久关联收藏、剪贴板安全转换预设、快捷入口；关联本身不授权。 |
| 6 | `workspace-clipboard-text` | 剪贴板文本 | 全部工具 → 剪贴板文本 | **目录标记部分/受限**。ClipboardReadBridge / V1 TaskService / PermissionService。用户显式读取；快照核验、预览、复制或清空均按各自确认合同。 |
| 7 | `workspace-favorite-add` | 添加常用入口 | 工作台 / 收藏 → 添加常用入口弹窗 | **目录标记部分/受限**。FavoritesBridge / FavoritesStore。稳定对象身份入藏；收藏不复制权限。 |
| 8 | `workspace-favorites` | 常用入口 | 工作台 / 收藏 → 收藏列表 | **目录标记部分/受限**。FavoritesBridge / FavoritesStore / NavigationService。持久化排序、对象有效性回核、失效清理和来源上下文返回。 |
| 9 | `workspace-launch-preview` | 工作空间启动前计划 | 工作空间 → 启动计划确认弹窗 | **目录标记部分/受限**。PlanPreviewBridge / WorkspaceExecutionBridge / WorkspaceService / PermissionService。逐目标身份和权限检查；取消只阻止尚未开始的入口。 |
| 10 | `file-rename-preview` | 重命名预览 | 文件 → 重命名预览弹窗（写入锁定） | **目录标记部分/受限**。FileRenamePreviewBridge / V1 FileOperationService。预览规则可保存；真实重命名保持 FILE-CORE03 LOCKED。 |
| 11 | `file-task-details` | 文件任务详情 | 文件 → 任务详情抽屉 | **目录标记部分/受限**。FileTaskHistoryBridge / TaskService。只读真实任务事实；未知不显示为空或成功。 |
| 12 | `files` | 文件工具 | 文件 → 目录授权、搜索与结果 | **目录标记部分/受限**。FileSearchBridge / FileSearchAdapter / PersistentFileDirectoryRegistry / TaskService。名称、类型、大小、时间筛选；来源目录身份和权限复核。 |
| 13 | `device-profile` | 设备档案 | 全部工具 / 设备 → 设备概览 | **目录标记部分/受限**。DeviceMonitorBridge / DeviceCore04Bridge / V1 sampling。按可用指标显示来源与时间；不可用不补造数据。 |
| 14 | `device-trends` | 设备历史趋势 | 全部工具 / 设备 → 趋势页签 | **目录标记部分/受限**。DeviceHistoryBridge / V1 trend analysis。只基于持久采样；缺测和采样空档保持显式。 |
| 15 | `diagnostics` | 本地自检与报告 | 全部工具 / 设备 → 自检与报告 | **目录标记部分/受限**。DeviceCore04Bridge / V1 read-only diagnostics。本地只读诊断与报告；不修复系统、不上传。 |
| 16 | `health-question-confirmation` | 健康问题确认 | 全部工具 / 设备 → 健康问题确认弹窗 | **目录标记部分/受限**。DeviceCore04Bridge / health record service。用户确认只记录确认，不等同于故障确诊或已修复。 |
| 17 | `health-records` | 健康记录 | 全部工具 / 设备 → 健康记录页签 | **目录标记部分/受限**。DeviceCore04Bridge / health record service。观察、处理和解决分别记录；用户输入不覆盖设备事实。 |
| 18 | `running-windows` | 运行窗口 | 全部工具 / 应用与窗口 → 运行窗口列表 | **目录标记部分/受限**。WindowSwitchLabBridge / V1 WindowsWindowBackend。主动刷新与选择；按 HWND、PID、创建身份和已登记应用核验。 |
| 19 | `running-windows-workspaces` | 工作空间运行视图 | 工作空间 → 空间内应用运行状态 | **目录标记部分/受限**。WorkspaceExecutionBridge / WindowSwitchLabBridge。工作空间目标与实际窗口独立匹配；发现不代表获准切换。 |
| 20 | `skills-apps-tasks` | 技能、应用与任务中心 | 全部工具 / 应用与窗口 → 应用、技能与任务中心 | **目录标记部分/受限**。ApplicationCatalogBridge / SkillCatalogBridge / ApplicationExecutionLabBridge / TaskService。应用登记、技能资格、任务事实分层显示。 |
| 21 | `skills-apps-tasks-apps` | 应用登记 | 全部工具 / 应用与窗口 → 应用登记页签 | **目录标记部分/受限**。ApplicationCatalogBridge / UserApplicationWorkspaceBridge / ApplicationDirectLaunchBridge。应用登记和执行许可分离；启动仍须单次身份核验与授权。 |
| 22 | `skills-apps-tasks-skills` | 通用技能目录 | 资料与技能 → 通用技能目录 | **目录标记部分/受限**。SkillCatalogBridge / V1 SkillRegistry / unified skill call route。内置与个人技能来源、启停和执行资格分别展示。 |
| 23 | `skills-apps-tasks-tasks` | 任务与权限记录中心 | 全部工具 / 协调 → 任务与权限记录 | **目录标记部分/受限**。ApplicationExecutionLabBridge / TaskService / permission audit。只读任务、事件与授权事实；未知不得重试。 |
| 24 | `personal-knowledge` | 私人闪记与资料库 | 资料与技能 → 闪记与资料库 | **目录标记部分/受限**。PersonalKnowledgeBridge / PersonalKnowledgeLabAdapter / V1 PersonalKnowledgeService。本地闪记和私人索引使用既有独立私人库。 |
| 25 | `personal-knowledge-index` | 本地文本索引 | 资料与技能 → 本地文本索引页签 | **目录标记部分/受限**。PersonalKnowledgeService / PersistentFileDirectoryRegistry。目录搜索权和正文读取权双层授权；缓存清理与权限回读分开。 |
| 26 | `personal-skill-editor` | 个人技能卡编辑器 | 资料与技能 → 个人技能编辑器 | **目录标记部分/受限**。PersonalSkillBridge / PersonalSkillTemplateService / WorkflowService.validate_definition。合法 2–8 步模板编辑；生成工作流默认停用、未授权。 |
| 27 | `personal-skill-invocation-preview` | 个人技能调用预览 | 资料与技能 → 调用预览弹窗 | **目录标记部分/受限**。PersonalSkillBridge / prepare_invocation / materialize / WorkspaceExecutionBridge。一次性预览绑定对象身份和版本；依赖目标仍走独立业务门禁。 |
| 28 | `personal-skills` | 个人技能卡 | 资料与技能 → 个人技能列表 | **目录标记部分/受限**。PersonalSkillTemplateService / PersonalSkillTemplateStore。技能配置跨会话恢复；启用不等于执行授权。 |
| 29 | `automation-rule-editor` | 自动化规则编辑器 | 自动化 → 规则编辑器 | **目录标记部分/受限**。AutomationRuleBridge / PersistentScheduleAutomationService / AutomationRuleService。V1 定义校验和版本控制；动作来源逐条限制。 |
| 30 | `automation-rules` | 自动化规则中心 | 自动化 → 规则页签 | **目录标记部分/受限**。AutomationRuleService / CoordinationService / WorkerFileLock。手动、已支持日程及设备事件受授权和准入约束；不运行任意脚本。 |
| 31 | `automation-rules-activity` | 自动化活动记录 | 自动化 → 活动页签 | **目录标记部分/受限**。AutomationRuleService.activities / run_events。通知动作是应用内持久活动，不是 Windows 系统通知。 |
| 32 | `automation-rules-runs` | 自动化运行记录 | 自动化 → 运行历史页签 | **目录标记部分/受限**。AutomationRuleService.list_runs / run_events。等待、运行、失败、跳过、取消、UNKNOWN 保持独立。 |
| 33 | `automation-workspace-plan` | 规则触发的工作空间计划 | 自动化 → 工作空间待确认计划 | **目录标记部分/受限**。start_from_automation / WorkspaceExecutionBridge。自动化来源不能替代人工审批或目标执行授权。 |
| 34 | `workflow` | 工作流中心 | 自动化 → 工作流页签 | **目录标记部分/受限**。WorkflowCenterBridge / WorkflowCenterLabAdapter / V1 WorkflowService / WorkflowRunner。保存、授权、审批和运行分开；自动化来源保持来源门禁。 |
| 35 | `workflow-approval-preview` | 工作流审批预览 | 自动化 → 审批预览弹窗 | **目录标记部分/受限**。WorkflowService / CoordinationService / workflow approval bridge。审批只作用于绑定版本与步骤；拒绝、等待、取消不冒称完成。 |
| 36 | `workflow-editor` | 工作流编辑器 | 自动化 → 工作流编辑器 | **目录标记部分/受限**。WorkflowService.validate_definition / update_workflow。合法步骤按序和版本管理；不开放文件写入或任意脚本。 |
| 37 | `coordination` | 任务协调 | 全部工具 / 协调 → 任务协调 | **目录标记部分/受限**。ScenarioInsightBridge / ProactiveCoordinationService / CoordinationService。事项来源、优先级、时效、处理状态取自持久事实。 |
| 38 | `insights` | 只读洞察 | 全部工具 / 协调 → 只读洞察 | **目录标记部分/受限**。LocalInsightService。摘要来源可追溯；事实、推断、建议、未知分开。 |
| 39 | `proactive-coordination` | 主动协调 | 全部工具 / 协调 → 主动协调 | **目录标记部分/受限**。ProactiveCoordinationService / event callbacks。事件节流至少 5 秒；无高频轮询；忽略不等于解决。 |
| 40 | `scenario-editor` | 情境规则编辑器 | 全部工具 / 协调 → 情境规则编辑器 | **目录标记部分/受限**。ScenarioInsightBridge / ScenarioService / CoordinationPreferenceStore。多条件草稿与脏状态受离页、关闭守卫保护。 |
| 41 | `scenarios` | 情境建议目录 | 全部工具 / 协调 → 情境建议目录 | **目录标记部分/受限**。ScenarioAdviceService / ScenarioService / LocalInsightService。本地证据缺失或过期时给出未知/不可用，不推定正常。 |
| 42 | `settings` | 设置与状态 | 设置（独立入口） → 外观与应用状态 | **目录标记部分/受限**。SettingsPreferenceService / PreferenceStore。偏好按 V2 数据边界持久化；恢复外观默认不删业务数据。 |
| 43 | `settings-shortcut-editor` | 快捷键编辑 | 设置（独立入口） → 快捷键分类 | **目录标记部分/受限**。SettingsPreferenceService / App.qml Shortcut。仅掌灯应用内快捷键；冲突校验，不注册系统全局热键。 |

## 导航合同

- 每个稳定 ID 具有一个主入口和一个语义明确的目标表面；多个 ID 可以合法共享页面、页签或弹窗。
- 搜索结果可进入真实页面或对象详情；搜索不会调用执行器、读取剪贴板、打开文件或消耗权限。
- 收藏、快捷命令和返回只定位对象，不复制权限；对象删除、撤权、版本失效后清除旧返回上下文。
- 空结果、读取失败、未授权、目标失效、部分完成和 UNKNOWN 是不同呈现状态。

本文件是设计入口映射，不是新的功能能力清单；各模块是否可用仍由真实服务/Bridge 返回。
